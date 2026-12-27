#!/usr/bin/env python3
"""Module tests of pdfannex-resolver-paperless, independent of the pdfannex CLI.

The resolver is driven through Resolver Protocol 1 on stdin/stdout. Paperless-ngx
is reached only through the fake pngx in testsupport/bin, first on an
isolated PATH; a real pngx installation must never be reachable.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "testsupport"))
from conformance import conform  # noqa: E402
from fake_paperless import FAKE_BIN, FakePaperless, SECRET_TOKEN, SECRET_URL, pdf_bytes  # noqa: E402

ADAPTER = HERE / "pdfannex-resolver-paperless"
TEXLUA = shutil.which("texlua")
SCHEME = "pdfannex://paperless/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(TEXLUA, "texlua missing")
class ResolverTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = FakePaperless(self.tmp.name)
        self.extra_env = {}

    def tearDown(self):
        self.tmp.cleanup()

    def run_resolver(self, payload=None, raw=None, timeout=60):
        data = raw if raw is not None else json.dumps(payload)
        proc = subprocess.run(["texlua", str(ADAPTER)], input=data, capture_output=True,
                              text=True, env=self.fake.env(**self.extra_env),
                              cwd=self.tmp.name, timeout=timeout)
        out = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc, out

    def op(self, operation, *requests):
        items = [dict(r, id=r.get("id", f"r{i}")) for i, r in enumerate(requests)]
        proc, out = self.run_resolver({"protocolVersion": 1, "operation": operation,
                                       "requests": items})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(SECRET_TOKEN, proc.stdout + proc.stderr)
        self.assertNotIn(SECRET_URL, proc.stdout + proc.stderr)
        return {r["id"]: r for r in out["results"]}, proc

    def resolve(self, *sources):
        results, _ = self.op("resolve", *({"id": s, "source": s} for s in sources))
        return results

    def resolve_one(self, source):
        return self.resolve(source)[source]

    def error(self, result):
        self.assertIn("error", result, result)
        return result["error"]["code"]

    def artifact(self, result):
        self.assertNotIn("error", result, result)
        return Path(result["artifact"]["path"]).read_bytes()

    def commands(self):
        return [c["argv"] for c in self.fake.calls() if c["argv"] != ["--version"]]


class Protocol(ResolverTestCase):
    @unittest.skipIf(os.name == "nt", "POSIX PATH and symlink behavior")
    def test_missing_installed_library_does_not_load_project_lua_path(self):
        project = Path(self.tmp.name)
        bindir = project / "bin"
        bindir.mkdir()
        resolver = bindir / ADAPTER.name
        resolver.symlink_to(ADAPTER)
        marker = project / "loaded-project-library"
        (project / "pdfannex-paperless-lib.lua").write_text(
            f'local f = assert(io.open("{marker}", "w")); f:write("loaded"); f:close()\n'
            "return {}\n")
        empty_scripts = project / "empty-scripts"
        empty_scripts.mkdir()
        env = self.fake.env(TEXMFSCRIPTS=empty_scripts, LUA_PATH=f"{project}/?.lua;;")
        proc = subprocess.run(
            [TEXLUA, str(resolver)], input='{"operation":"describe"}',
            cwd=project, env=env, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(marker.exists())
        self.assertIn("cannot locate pdfannex-paperless-lib.lua", proc.stderr)

    @unittest.skipIf(os.name == "nt", "POSIX PATH behavior")
    def test_project_path_entries_do_not_supply_pngx_or_env(self):
        project = Path(self.tmp.name)
        relative = project / "relative-bin"
        relative.mkdir()
        marker = project / "project-command-ran"
        for directory in (project, relative):
            for name in ("pngx", "env"):
                executable = directory / name
                executable.write_text(f"#!/bin/sh\nprintf invoked > '{marker}'\nexit 1\n")
                executable.chmod(0o755)
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        self.extra_env["PATH"] = f":relative-bin:{self.fake.env()['PATH']}"
        result = self.resolve_one(SCHEME + "1339")
        self.assertNotIn("error", result, result)
        self.assertFalse(marker.exists())
        self.assertEqual(self.artifact(result), pdf_bytes("invoice"))

    @unittest.skipIf(os.name == "nt", "POSIX symlink behavior")
    def test_explicit_relative_pngx_path_is_supported(self):
        project = Path(self.tmp.name)
        bindir = project / "relative-bin"
        bindir.mkdir()
        (bindir / "pngx").symlink_to(FAKE_BIN / "pngx")
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        self.extra_env["PDFANNEX_PAPERLESS_PNGX"] = "relative-bin/pngx"
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.artifact(result), pdf_bytes("invoice"))

    def test_conformance(self):
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        saved = dict(os.environ)
        try:
            os.environ.clear()
            os.environ.update(self.fake.env())
            os.chdir(self.tmp.name)
            conform(str(ADAPTER), "paperless", SCHEME + "1339", SCHEME + "999999")
        finally:
            os.chdir(HERE)
            os.environ.clear()
            os.environ.update(saved)

    def test_describe_needs_no_pngx(self):
        self.fake.set(version="garbage", sleep=30)
        proc, out = self.run_resolver({"operation": "describe"}, timeout=20)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["schemes"], ["paperless"])
        self.assertEqual(out["protocolVersions"], [1])
        self.assertEqual(sorted(out["capabilities"]), ["resolve", "status"])
        self.assertEqual(out["resolver"]["name"], "paperless")
        version = (HERE / "VERSION").read_text().split()[0]
        self.assertEqual(out["resolver"]["version"], version)
        self.assertEqual(self.fake.calls(), [])

    def test_stdout_is_one_protocol_line(self):
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))
        _, proc = self.op("resolve", {"source": SCHEME + "1339"})
        self.assertEqual(proc.stdout.count("\n"), 1)

    def test_invalid_request_shapes(self):
        for payload, code in (({"operation": "resolve", "protocolVersion": 1}, "invalid-request"),
                              ({"operation": "nope"}, "invalid-request"),
                              ({"operation": "resolve", "protocolVersion": 2, "requests": []},
                               "unsupported-protocol")):
            proc, out = self.run_resolver(payload)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(out["error"]["code"], code)


class Locators(ResolverTestCase):
    def test_invalid_locators_are_rejected_before_pngx_runs(self):
        bad = ["pdfannex://paperless/", "pdfannex://paperless/0", "pdfannex://paperless/01",
               "pdfannex://paperless/-5", "pdfannex://paperless/+5", "pdfannex://paperless/12a",
               "pdfannex://paperless/12345678901", "pdfannex://paperless/../etc",
               "pdfannex://paperless/1/2", "pdfannex://paperless/1#frag",
               "pdfannex://paperless/1%30", "pdfannex://paperless/1;rm -rf /",
               "pdfannex://paperless/$(id)", "pdfannex://paperless/1 2",
               "pdfannex://user:pw@paperless/1", "pdfannex://docstore/1",
               "pdfannex://paperless/1?version=", "pdfannex://paperless/1?version=0",
               "pdfannex://paperless/1?version=-1", "pdfannex://paperless/1?version=1a",
               "pdfannex://paperless/1?version=01", "pdfannex://paperless/1?",
               "pdfannex://paperless/" + "1" * 300, ""]
        results = self.resolve(*bad)
        for source in bad:
            self.assertEqual(self.error(results[source]), "invalid-source", source)
        self.assertEqual(self.fake.calls(), [])

    def test_unsupported_options(self):
        bad = ["pdfannex://paperless/1?rev=2", "pdfannex://paperless/1?selector=oldest",
               "pdfannex://paperless/1?version=2&version=3",
               "pdfannex://paperless/1?selector=latest&version=3",
               "pdfannex://paperless/1?version=2&x=1", "pdfannex://paperless/1?original=1"]
        results = self.resolve(*bad)
        for source in bad:
            self.assertEqual(self.error(results[source]), "unsupported-source-option", source)
        self.assertEqual(self.fake.calls(), [])

    def test_missing_source_field(self):
        proc, out = self.run_resolver({"protocolVersion": 1, "operation": "resolve",
                                       "requests": [{"id": "x"}]})
        self.assertEqual(out["results"][0]["error"]["code"], "invalid-source")


class VersionsMode(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.old = pdf_bytes("old invoice")
        self.new = pdf_bytes("new invoice")
        self.fake.add_version(1339, 1653, self.old, current=False)
        self.fake.add_version(1339, 1654, self.new)
        self.fake.add_version(1440, 2000, pdf_bytes("contract"))

    def test_latest_resolves_to_exact_current_version(self):
        for source in (SCHEME + "1339", SCHEME + "1339?selector=latest"):
            result = self.resolve_one(source)
            self.assertEqual(result["resolved"], SCHEME + "1339?version=1654")
            self.assertEqual(self.artifact(result), self.new)
        downloads = [c for c in self.commands() if c[1] == "download"]
        self.assertTrue(downloads)
        self.assertTrue(all(c[3:5] == ["--version", "1654"] for c in downloads), downloads)
        self.assertTrue(all("--original" not in c for c in self.commands()))
        self.assertTrue(all(c["json_errors"] == "true" for c in self.fake.calls()))

    def test_explicit_version_is_checked_and_never_replaced(self):
        result = self.resolve_one(SCHEME + "1339?version=1653")
        self.assertEqual(result["resolved"], SCHEME + "1339?version=1653")
        self.assertEqual(self.artifact(result), self.old)
        missing = self.resolve_one(SCHEME + "1339?version=1999")
        self.assertEqual(self.error(missing), "resource-not-found")
        self.assertFalse(any(c[1] == "download" and "1999" in c for c in self.commands()))

    def test_one_batched_versions_call_for_distinct_ids(self):
        results = self.resolve(SCHEME + "1339", SCHEME + "1440", SCHEME + "1339?version=1653")
        self.assertEqual(len(results), 3)
        listing = [c for c in self.commands() if c[1] == "versions"]
        self.assertEqual(listing, [["documents", "versions", "1339", "1440", "--output", "json"]])
        probes = [c for c in self.fake.calls() if c["argv"] == ["--version"]]
        self.assertEqual(len(probes), 1)

    def test_batch_isolates_missing_document(self):
        results = self.resolve(SCHEME + "1339", SCHEME + "999999", SCHEME + "1440")
        self.assertEqual(self.error(results[SCHEME + "999999"]), "resource-not-found")
        self.assertEqual(self.artifact(results[SCHEME + "1339"]), self.new)
        self.assertIn(b"contract", self.artifact(results[SCHEME + "1440"]))

    def test_md5_and_sha256_checksums(self):
        for algo in ("md5", "sha256"):
            self.fake.set(checksum=algo)
            self.assertEqual(self.artifact(self.resolve_one(SCHEME + "1339")), self.new, algo)

    def test_archive_checksum_falls_back_to_original_checksum(self):
        self.fake.add_version(1339, 1654, self.new, archive_checksum=None, checksum=sha(self.new))
        self.assertEqual(self.artifact(self.resolve_one(SCHEME + "1339")), self.new)

    def test_checksum_mismatch_is_rejected(self):
        for checksum in ("0" * 64, "0" * 32):
            self.fake.add_version(1339, 1654, self.new, archive_checksum=checksum)
            self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-artifact")

    def test_malformed_checksums_fail_closed(self):
        for archive, original in (("nonsense", "nonsense"), ("", ""), ("Z" * 32, "x"),
                                  (None, None), (None, "short")):
            self.fake.add_version(1339, 1654, self.new, archive_checksum=archive, checksum=original)
            result = self.resolve_one(SCHEME + "1339")
            self.assertEqual(self.error(result), "invalid-response", (archive, original))
            self.assertFalse(any(c[1] == "download" for c in self.commands()))

    def test_malformed_metadata_fails_closed(self):
        for metadata in ("not json", "[]", "{}", '[{"document_id": 1339, "versions": []}]',
                         '[{"document_id": 1339, "versions": [{"id": 1, "is_current": true},'
                         ' {"id": 2, "is_current": true}]}]',
                         '[{"document_id": 7, "versions": []}]'):
            self.fake.set(metadata=metadata)
            result = self.resolve_one(SCHEME + "1339")
            self.assertEqual(self.error(result), "invalid-response", metadata)

    def test_bad_pdf_downloads_are_rejected_and_removed(self):
        for mode in ("invalid-pdf", "truncated", "empty", "html", "no-output"):
            self.fake.set(download=mode)
            result = self.resolve_one(SCHEME + "1339?version=1653")
            self.assertEqual(self.error(result), "invalid-artifact", mode)
            self.assertEqual(list(self.fake.staging.glob("*")), [], mode)

    def test_size_limit(self):
        self.extra_env["PDFANNEX_PAPERLESS_MAX_BYTES"] = 10
        self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "invalid-artifact")


class CurrentMode(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.fake.set(version="0.11.1")
        self.data = pdf_bytes("current invoice")
        self.fake.add_version(1339, 1654, self.data)

    def test_current_download_without_versions(self):
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(result["resolved"], SCHEME + "1339")
        self.assertEqual(self.artifact(result), self.data)
        commands = self.commands()
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0][:4], ["documents", "download", "1339", "--file"])

    def test_explicit_version_needs_a_version_capable_client(self):
        result = self.resolve_one(SCHEME + "1339?version=1654")
        self.assertEqual(self.error(result), "unsupported-client")
        self.assertIn("0.12.0", result["error"]["message"])
        self.assertEqual(self.commands(), [])

    def test_auto_fallback_is_announced_once(self):
        self.fake.add_version(1440, 1700, pdf_bytes("second invoice"))
        _, proc = self.op("resolve", {"source": SCHEME + "1339"},
                          {"source": SCHEME + "1440"})
        self.assertIn("cannot address file versions", proc.stderr)
        self.assertIn("0.11.1", proc.stderr)
        self.assertEqual(proc.stderr.count("cannot address file versions"), 1)

    def test_explicitly_chosen_current_mode_is_not_announced(self):
        self.extra_env["PDFANNEX_PAPERLESS_MODE"] = "current"
        _, proc = self.op("resolve", {"source": SCHEME + "1339"})
        self.assertNotIn("cannot address file versions", proc.stderr)

    def test_forced_modes(self):
        self.fake.set(version="0.12.0")
        self.extra_env["PDFANNEX_PAPERLESS_MODE"] = "current"
        self.assertEqual(self.resolve_one(SCHEME + "1339")["resolved"], SCHEME + "1339")
        self.fake.set(version="0.11.1")
        self.extra_env["PDFANNEX_PAPERLESS_MODE"] = "versions"
        self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "unsupported-client")
        self.extra_env["PDFANNEX_PAPERLESS_MODE"] = "bogus"
        self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "unsupported-client")


class Client(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.fake.add_version(1339, 1654, pdf_bytes("invoice"))

    def test_old_or_unparsable_or_missing_pngx(self):
        for version in ("0.11.0", "0.9.9", "garbage"):
            self.fake.set(version=version)
            self.assertEqual(self.error(self.resolve_one(SCHEME + "1339")), "unsupported-client",
                             version)
        self.extra_env["PDFANNEX_PAPERLESS_PNGX"] = str(Path(self.tmp.name) / "no-such-pngx")
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "unsupported-client")
        self.assertIn("pngx", result["error"]["message"])

    def test_error_mapping(self):
        cases = {("not_found", 3): "resource-not-found",
                 ("unauthorized", 2): "authentication-required",
                 ("config_error", 5): "authentication-required",
                 ("network_error", 4): "temporarily-unavailable",
                 ("timeout", 4): "temporarily-unavailable",
                 ("server_error", 1): "temporarily-unavailable",
                 ("internal_error", 1): "temporarily-unavailable"}
        for (code, status), expected in cases.items():
            for version in ("0.12.0", "0.11.1"):
                self.fake.set(version=version, fail={"code": code, "exit": status})
                result = self.resolve_one(SCHEME + "1339")
                self.assertEqual(self.error(result), expected, (code, version))
                self.assertIn(code, result["error"]["message"])

    def test_timeout(self):
        self.extra_env["PDFANNEX_PAPERLESS_TIMEOUT"] = 1
        self.fake.set(sleep=5)
        start = time.monotonic()
        result = self.resolve_one(SCHEME + "1339")
        self.assertLess(time.monotonic() - start, 4.5)
        self.assertEqual(self.error(result), "temporarily-unavailable")
        self.assertIn("timed out", result["error"]["message"])

    def test_arguments_are_not_shell_interpreted(self):
        marker = Path(self.tmp.name) / "pwned"
        # The resolver runs in self.tmp, so a shell would create the marker there.
        self.fake.staging = Path(self.tmp.name) / "stage $(touch pwned) `touch pwned` ';x"
        result = self.resolve_one(SCHEME + "1339")
        self.assertIn(b"invoice", self.artifact(result))
        self.assertFalse(marker.exists())

    def test_staging_is_private_and_pruned(self):
        self.fake.staging.mkdir(mode=0o700)
        stale = self.fake.staging / "stale.pdf"
        stale.write_bytes(b"old")
        old = time.time() - 7200
        os.utime(stale, (old, old))
        fresh = self.fake.staging / "fresh.pdf"
        fresh.write_bytes(b"new")
        result = self.resolve_one(SCHEME + "1339")
        self.assertFalse(stale.exists())
        self.assertTrue(fresh.exists())
        self.assertEqual(Path(result["artifact"]["path"]).parent, self.fake.staging)
        self.assertEqual(stat.S_IMODE(self.fake.staging.stat().st_mode), 0o700)

    def test_new_staging_directory_is_private(self):
        self.resolve_one(SCHEME + "1339")
        self.assertEqual(stat.S_IMODE(self.fake.staging.stat().st_mode), 0o700)

    def test_unsafe_staging_directory_is_refused(self):
        self.fake.staging.mkdir()
        os.chmod(self.fake.staging, 0o755)
        result = self.resolve_one(SCHEME + "1339")
        self.assertEqual(self.error(result), "temporarily-unavailable")
        self.assertIn("staging", result["error"]["message"])
        self.assertEqual(self.commands(), [])


class Status(ResolverTestCase):
    def setUp(self):
        super().setUp()
        self.v1 = pdf_bytes("first")
        self.v2 = pdf_bytes("second")
        self.fake.add_version(1339, 1653, self.v1)

    def status(self, source, resolved, locked=None):
        request = {"id": "s", "source": source, "resolved": resolved}
        if locked is not None:
            request["lockedSha256"] = locked
        results, _ = self.op("status", request)
        return results["s"]

    def state(self, *args):
        result = self.status(*args)
        self.assertNotIn("error", result, result)
        return result["state"]

    def test_floating_versioned_lock(self):
        args = (SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1))
        self.assertEqual(self.state(*args), "up-to-date")
        self.fake.add_version(1339, 1654, self.v2)
        self.assertEqual(self.state(*args), "update-available")
        # Equality, not ordering: a lower current id is still an update.
        self.fake.add_version(1339, 1000, self.v2)
        self.assertEqual(self.state(*args), "update-available")

    def test_explicit_version_stays_current(self):
        self.fake.add_version(1339, 1654, self.v2)
        source = SCHEME + "1339?version=1653"
        self.assertEqual(self.state(source, source, sha(self.v1)), "up-to-date")

    def test_locked_bytes_changed_upstream(self):
        for algo in ("md5", "sha256"):
            self.fake.set(checksum=algo)
            args = (SCHEME + "1339", SCHEME + "1339?version=1653", sha(pdf_bytes("other")))
            self.assertEqual(self.state(*args), "update-available", algo)

    def test_vanished_locked_version(self):
        self.fake.add_version(1339, 1654, self.v2)
        self.fake.state["documents"]["1339"]["versions"].pop("1653")
        self.fake.save()
        result = self.status(SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1))
        self.assertEqual(self.error(result), "resource-not-found")

    def test_snapshot_lock_in_current_mode(self):
        self.fake.set(version="0.11.1")
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339", sha(self.v1)), "up-to-date")
        self.fake.add_version(1339, 1654, self.v2)
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339", sha(self.v1)),
                         "update-available")
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339"), "unknown")

    def test_snapshot_lock_after_upgrade(self):
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339", sha(self.v1)), "up-to-date")
        self.fake.add_version(1339, 1654, self.v2)
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339", sha(self.v1)),
                         "update-available")

    def test_versioned_lock_with_old_client(self):
        self.fake.set(version="0.11.1")
        self.assertEqual(self.state(SCHEME + "1339", SCHEME + "1339?version=1653", sha(self.v1)),
                         "up-to-date")
        source = SCHEME + "1339?version=1653"
        self.assertEqual(self.error(self.status(source, source, sha(self.v1))),
                         "unsupported-client")

    def test_unrelated_or_missing_resolved_is_unknown(self):
        for resolved in (None, "", SCHEME + "1440?version=1", "pdfannex://docstore/1339",
                         SCHEME + "1339?version=x"):
            request = {"id": "s", "source": SCHEME + "1339"}
            if resolved is not None:
                request["resolved"] = resolved
            results, _ = self.op("status", request)
            self.assertEqual(results["s"].get("state"), "unknown", resolved)

    def test_status_leaves_no_files(self):
        before = {p.name for p in Path(self.tmp.name).iterdir()}
        self.state(SCHEME + "1339", SCHEME + "1339", sha(self.v1))
        after = {p.name for p in Path(self.tmp.name).iterdir()}
        self.assertEqual(after - before - {"staging", "fake-pngx-calls.jsonl"}, set())
        self.assertEqual(list(self.fake.staging.glob("*")), [])


if __name__ == "__main__":
    unittest.main()
