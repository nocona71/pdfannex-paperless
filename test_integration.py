"""Integration: the pinned pdfannex CLI with pdfannex-resolver-paperless.

Uses the pinned pdfannex release (core_dependency.py) and the simulated server in
testsupport/; no real Paperless-ngx server is contacted. Covers the
handoff's acceptance list: mixed local and Paperless-ngx sources with repeated
page ranges, an offline locked rebuild with zero requests, a controlled
update, exact recovery, snapshot (Paperless-ngx 2.x) semantics, tamper detection and
failed-batch preservation. The project directory contains a space.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from core_dependency import CLI, CORE, ensure_release

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "testsupport"))
from fake_paperless import FakePaperless, FAKE_TOKEN, system_env  # noqa: E402

NEEDS = all(shutil.which(t) for t in ("texlua", "pdflatex", "pdftotext"))
PAGES = r"\documentclass{article}\pagestyle{empty}\begin{document}%s\end{document}"

HOST = r"""\documentclass{article}
\usepackage{pdfannex-paperless}
\pdfannexsetup{page-style=empty}
\begin{document}
See \annexref{invoice} on page~\annexpageref{invoice}.
Read \annexlink{invoice}{the full invoice}.
\listofannexes
\includeannex[label=contract]{contract.pdf}{Contract}
\includepaperless[label=invoice,pages=1-2]{1339}{Invoice}
\includepaperless[pages=3]{1339}{Invoice, last page}
\includeannex{pdfannex://paperless/1339?version=1653}{Earlier invoice}
\end{document}
"""


def make_pdf(directory, name, *pages):
    (directory / f"{name}.tex").write_text(PAGES % r"\newpage ".join(pages))
    subprocess.run(["pdflatex", "-interaction=batchmode", f"{name}.tex"], cwd=directory,
                   check=True, capture_output=True)
    for ext in ("tex", "aux", "log"):
        (directory / f"{name}.{ext}").unlink()
    return (directory / f"{name}.pdf").read_bytes()


@unittest.skipUnless(shutil.which("pdflatex"), "pdflatex missing")
class AdapterStyle(unittest.TestCase):
    def test_older_core_without_source_command_fails_clearly(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "pdfannex.sty").write_text(
                r"\ProvidesPackage{pdfannex}[2026/05/01 v0.2.0]" + "\n\\endinput\n")
            (d / "check.tex").write_text(
                r"\documentclass{article}\usepackage{pdfannex-paperless}"
                r"\begin{document}x\end{document}")
            env = {**system_env(), "PATH": os.environ["PATH"], "HOME": str(d),
                   "TEXINPUTS": os.pathsep.join([str(d), str(HERE), str(CORE), ""])}
            run = subprocess.run(
                ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "check.tex"],
                cwd=d, env=env, capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(
                r"pdfannex does not provide \NewAnnexSource", run.stdout + run.stderr)


@unittest.skipUnless(NEEDS, "TeX tools missing")
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_release()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = FakePaperless(Path(self.tmp.name) / "paperless")
        self.d = Path(self.tmp.name) / "my project"
        self.d.mkdir()
        src = Path(self.tmp.name) / "sources"
        src.mkdir()
        self.inv_old = make_pdf(src, "old", "OLDONE", "OLDTWO", "OLDTHREE")
        self.inv = make_pdf(src, "inv", "INVONE", "INVTWO", "INVTHREE")
        self.inv_new = make_pdf(src, "new", "NEWONE", "NEWTWO", "NEWTHREE")
        make_pdf(self.d, "contract", "CONTRACTTEXT")
        self.fake.add_version(1339, 1653, self.inv_old, current=False)
        self.fake.add_version(1339, 1654, self.inv)
        (self.d / "host.tex").write_text(HOST)
        self.online = self.fake.env()
        self.online["PATH"] = f"{HERE}{os.pathsep}{self.online['PATH']}"
        self.online["TEXINPUTS"] = f"{CORE}{os.pathsep}{HERE}{os.pathsep}"
        self.offline = dict(self.online)
        for name in ("PDFANNEX_PAPERLESS_URL", "PDFANNEX_PAPERLESS_TOKEN"):
            del self.offline[name]
        self.assertEqual(self.cli("init").returncode, 0)

    def tearDown(self):
        self.fake.close()
        self.tmp.cleanup()

    def cli(self, *args, env=None):
        return subprocess.run(["texlua", str(CLI), *args], cwd=self.d, env=env or self.online,
                              capture_output=True, text=True)

    def tex(self, env=None):
        # No -halt-on-error: the discovery pass reports unresolved sources but records them.
        return subprocess.run(["pdflatex", "-interaction=nonstopmode", "host.tex"], cwd=self.d,
                              env=env or self.online, capture_output=True, text=True)

    def build(self, env=None):
        self.tex(env)
        prepared = self.cli("prepare", "host.tex", env=env)
        self.assertEqual(prepared.returncode, 0, prepared.stderr)
        for _ in range(2):
            run = self.tex(env)
        self.assertEqual(run.returncode, 0, run.stdout[-2000:])
        self.assertNotIn("undefined", (self.d / "host.log").read_text(errors="replace"))
        return subprocess.run(["pdftotext", "host.pdf", "-"], cwd=self.d, capture_output=True,
                              text=True, check=True).stdout

    def lock(self):
        return json.loads((self.d / "pdfannex.lock").read_text())["sources"]

    def state(self):
        return ((self.d / "pdfannex.lock").read_text(),
                (self.d / ".pdfannex/resolved.tex").read_text())

    def downloads(self):
        return [c["version"] for c in self.fake.calls("download")]

    def test_mixed_sources_and_repeated_ranges(self):
        text = self.build()
        order = ["CONTRACTTEXT", "INVONE", "INVTWO", "INVTHREE", "OLDONE", "OLDTWO", "OLDTHREE"]
        positions = [text.index(word) for word in order]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(text.count("INVTHREE"), 1)
        self.assertIn("the full invoice", text)
        self.assertNotIn("NEWONE", text)
        lock = self.lock()
        self.assertEqual(sorted(lock), ["pdfannex://file/contract.pdf",
                                        "pdfannex://paperless/1339",
                                        "pdfannex://paperless/1339?version=1653"])
        self.assertEqual(lock["pdfannex://paperless/1339"]["resolved"],
                         "pdfannex://paperless/1339?version=1654")
        self.assertEqual(lock["pdfannex://paperless/1339?version=1653"]["resolved"],
                         "pdfannex://paperless/1339?version=1653")
        # The same locator used twice is resolved and downloaded once.
        self.assertEqual(self.downloads().count("1654"), 1)
        self.assertEqual(self.cli("verify", "host.tex").returncode, 0)

    def test_locked_rebuild_is_offline(self):
        first = self.build()
        self.fake.clear_calls()
        for name in ("host.aux", "host.pdf", "host.pdfannex-requests"):
            (self.d / name).unlink()
        second = self.build(env=self.offline)
        self.assertEqual(self.fake.calls(), [])
        self.assertEqual(first, second)
        self.assertEqual(self.cli("verify", "host.tex", env=self.offline).returncode, 0)

    def test_remote_change_needs_explicit_update(self):
        self.build()
        before = self.state()
        self.fake.add_version(1339, 1655, self.inv_new)
        status = self.cli("status", "host.tex")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("update-available pdfannex://paperless/1339\n", status.stdout)
        self.assertIn("up-to-date       pdfannex://paperless/1339?version=1653", status.stdout)
        self.assertEqual(self.state(), before)
        text = self.build()
        self.assertIn("INVONE", text)
        self.assertNotIn("NEWONE", text)
        self.assertEqual(self.state(), before)
        updated = self.cli("update", "host.tex")
        self.assertEqual(updated.returncode, 0, updated.stderr)
        lock = self.lock()
        self.assertEqual(lock["pdfannex://paperless/1339"]["resolved"],
                         "pdfannex://paperless/1339?version=1655")
        self.assertEqual(lock["pdfannex://paperless/1339?version=1653"]["resolved"],
                         "pdfannex://paperless/1339?version=1653")
        text = self.build()
        self.assertIn("NEWONE", text)
        self.assertIn("OLDONE", text)
        self.assertNotIn("INVONE", text)

    def test_missing_versioned_object_is_restored_exactly(self):
        self.build()
        before = self.state()
        self.fake.add_version(1339, 1655, self.inv_new)
        shutil.rmtree(self.d / ".pdfannex/objects")
        self.fake.clear_calls()
        prepared = self.cli("prepare", "host.tex")
        self.assertEqual(prepared.returncode, 0, prepared.stderr)
        self.assertEqual(self.state(), before)
        self.assertEqual(sorted(self.downloads()), ["1653", "1654"])
        self.assertEqual(self.cli("verify", "host.tex").returncode, 0)

    def test_document_merged_as_version_is_restored_without_stored_pdf(self):
        # Only the lock is left, as in a Git repository without .pdfannex/.
        (self.d / "host.tex").write_text(
            r"\documentclass{article}\usepackage{pdfannex-paperless}\begin{document}"
            r"\includepaperless{1500}{Order}\end{document}")
        self.fake.add_version(1500, 1500, self.inv_old)
        self.tex()
        self.assertEqual(self.cli("prepare", "host.tex").returncode, 0)
        lock = (self.d / "pdfannex.lock").read_bytes()
        self.fake.merge_as_version(1500, 1339)
        shutil.rmtree(self.d / ".pdfannex")
        run = self.cli("prepare", "host.tex")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("document 1500 is now version 1500 of document 1339", run.stderr)
        self.assertEqual((self.d / "pdfannex.lock").read_bytes(), lock)
        self.assertEqual(self.cli("verify", "host.tex").returncode, 0)
        # `update` keeps the locked file, although document 1339 has others.
        self.assertEqual(self.cli("update", "host.tex").returncode, 0)
        self.assertEqual((self.d / "pdfannex.lock").read_bytes(), lock)

    def test_snapshot_locking_on_an_old_server(self):
        self.fake.set(server="2")
        (self.d / "host.tex").write_text(HOST.replace(
            r"\includeannex{pdfannex://paperless/1339?version=1653}{Earlier invoice}", ""))
        text = self.build()
        self.assertIn("INVTHREE", text)
        self.assertEqual(self.lock()["pdfannex://paperless/1339"]["resolved"],
                         "pdfannex://paperless/1339")
        # Unchanged upstream: a lost object is fetched again and matches the lock.
        shutil.rmtree(self.d / ".pdfannex/objects")
        self.assertEqual(self.cli("prepare", "host.tex").returncode, 0)
        before = self.state()
        # Changed upstream: the old snapshot cannot be recovered.
        self.fake.add_version(1339, 1655, self.inv_new)
        self.assertIn("update-available pdfannex://paperless/1339\n",
                      self.cli("status", "host.tex").stdout)
        shutil.rmtree(self.d / ".pdfannex/objects")
        failed = self.cli("prepare", "host.tex")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("hash mismatch", failed.stderr)
        self.assertEqual(self.state(), before)

    def test_explicit_version_needs_versions_support(self):
        self.fake.set(server="2")
        self.tex()
        failed = self.cli("prepare", "host.tex")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("unsupported-server", failed.stderr)
        self.assertFalse(self.lock())  # the core writes an empty table as []

    def test_verify_detects_tampering(self):
        self.build()
        objects = sorted((self.d / ".pdfannex/objects").rglob("*.pdf"))
        objects[0].write_bytes(objects[0].read_bytes() + b"\n% tampered\n")
        failed = self.cli("verify", "host.tex", env=self.offline)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("hash does not match", failed.stderr)

    def test_failed_batch_keeps_lock_and_map(self):
        self.build()
        before = self.state()
        for fail in ({"status": 503}, {"status": 401, "on": ["download"]}):
            self.fake.add_version(1339, 1655, self.inv_new)
            self.fake.set(fail=fail)
            failed = self.cli("update", "host.tex")
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(self.state(), before)
            self.assertNotIn(FAKE_TOKEN, failed.stdout + failed.stderr)

    def test_shipped_examples_build(self):
        make_pdf(self.d, "receipt", "RECEIPTTEXT")
        for name, server, expected in (("invoice-versions", "3", "OLDONE"),
                                       ("invoice-current", "2", "RECEIPTTEXT")):
            # Fresh project state per example, so each mode really resolves.
            for stale in ("host.aux", "host.pdfannex-requests", "pdfannex.lock"):
                (self.d / stale).unlink(missing_ok=True)
            shutil.rmtree(self.d / ".pdfannex", ignore_errors=True)
            self.assertEqual(self.cli("init").returncode, 0)
            self.fake.set(server=server)
            shutil.copy(HERE / "examples" / f"{name}.tex", self.d / "host.tex")
            # The versions example pins 1654; make it an older, distinct version.
            self.fake.add_version(1339, 1654, self.inv_old, current=False)
            self.fake.add_version(1339, 1655, self.inv)
            text = self.build()
            expected_resolved = ("pdfannex://paperless/1339?version=1655" if server == "3"
                                 else "pdfannex://paperless/1339")
            self.assertEqual(self.lock()["pdfannex://paperless/1339"]["resolved"],
                             expected_resolved)
            self.assertIn("INVONE", text)
            self.assertIn(expected, text)

    def test_letter_example_builds_with_enclosure_list(self):
        """The list heading must work in a class without \\section (scrlttr2)."""
        self.assertEqual(self.cli("init").returncode, 0)
        self.fake.set(server="2")
        self.fake.add_version(1339, 1655, self.inv)
        shutil.copy(HERE / "examples" / "letter-enclosures.tex", self.d / "host.tex")
        text = self.build()
        self.assertIn("Enclosures", text)
        self.assertIn("Enclosure 1: Invoice INV-2026-0815", text)
        self.assertIn("Enclosure 2: Terms and conditions", text)
        self.assertIn("INVONE", text)
        self.assertIn("INVTWO", text)

    def test_local_only_document_needs_no_provider(self):
        (self.d / "host.tex").write_text(
            r"\documentclass{article}\usepackage{pdfannex}\begin{document}"
            r"\includeannex{contract.pdf}{Contract}\end{document}")
        env = dict(self.offline)
        env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep) if p != str(HERE))
        text = self.build(env=env)
        self.assertIn("CONTRACTTEXT", text)
        self.assertEqual(self.fake.calls(), [])


if __name__ == "__main__":
    unittest.main()
