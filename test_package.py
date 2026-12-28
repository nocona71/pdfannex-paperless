"""Build and exercise the standalone CTAN/TDS package installation."""

import json
import os
from pathlib import Path
import re
import shutil
import sys
import subprocess
import tempfile
import unittest
import zipfile

from core_dependency import ensure_release

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "testsupport"))
from fake_paperless import SECRET_TOKEN, FakePaperless  # noqa: E402
BUILD_INPUTS = (
    "build.lua",
    "Makefile",
    "pdfannex-paperless.sty",
    "pdfannex-resolver-paperless",
    "pdfannex-paperless-lib.lua",
    "scripts",
    "ctan",
)
CAN_PACKAGE = shutil.which("l3build")
CAN_INSTALL_TEST = (
    CAN_PACKAGE
    and all(
        shutil.which(tool)
        for tool in ("texlua", "pdflatex", "pdftotext", "curl", "kpsewhich")
    )
)
CAN_LATEXMK_TEST = CAN_INSTALL_TEST and shutil.which("latexmk")
LATEXMK_TEST_ENGINES = [("-pdf", "pdflatex")]
LATEXMK_TEST_ENGINES.extend(
    (f"-{engine}", engine)
    for engine in ("xelatex", "lualatex")
    if shutil.which(engine)
)

SOURCE_PDF = r"\documentclass{article}\pagestyle{empty}\begin{document}%s\end{document}"
HOST_TEX = r"""\documentclass{article}\usepackage{pdfannex-paperless}
\begin{document}
\includepaperless[page-style=empty]{1339}{Memo}
\includeannex[page-style=empty]{a.pdf}{Plain}
\end{document}
"""
SHOWCASE_TEX = r"""\documentclass[a4paper,11pt]{article}
\usepackage{pdfannex-paperless}
\pdfannexsetup{
    heading=Annexes,
    layout=footer-safe,
    page-style=plain
}
\begin{document}
Body.
\includeannex[label=one]{a1.pdf}{First}
\includeannex[label=three,layout=footer-safe]{a3.pdf}{Third}
\includeannex[layout=framed]{a1.pdf}{Framed}
\listofannexes
\section{Project summary}
The local appendix is \annexref{local} on page \annexpageref{local}.
The current project memo is \annexref{memo} on page \annexpageref{memo}.
\includeannex[label=local]{local.pdf}{Locally supplied appendix}
\includepaperless[label=memo]{1339}{Project memo from Paperless-ngx}
\end{document}
"""


def run(command, cwd, env, check=True):
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, check=check)


def provide_core(texmf, version="0.9.0"):
    """What the installer looks at to find the core."""
    style = Path(texmf) / "tex/latex/pdfannex/pdfannex.sty"
    style.parent.mkdir(parents=True, exist_ok=True)
    style.write_text("\\ProvidesPackage{pdfannex}[2026/05/01 v%s PDF annexes] %% x\n" % version)


def make_pdf(cwd, name, text, env):
    (Path(cwd) / f"{name}.tex").write_text(SOURCE_PDF % text)
    run([shutil.which("pdflatex"), "-interaction=batchmode", f"{name}.tex"], cwd, env)


@unittest.skipUnless(CAN_PACKAGE, "l3build missing")
class AdapterPackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.project = Path(cls.tmp.name) / "project"
        cls.project.mkdir()
        for name in BUILD_INPUTS:
            source = HERE / name
            target = cls.project / name
            if source.is_dir():
                ignore = shutil.ignore_patterns("*.pdf") if name == "ctan" else None
                shutil.copytree(source, target, ignore=ignore)
            else:
                shutil.copy2(source, target)
        result = run(["make", "package"], cls.project, os.environ.copy(), check=False)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        cls.archive = cls.project / "pdfannex-paperless-ctan.zip"
        cls.tds_archive = cls.project / "build/distrib/tds/pdfannex-paperless.tds.zip"
        cls.core_tds_archive = None
        if CAN_INSTALL_TEST:
            cls.core_tds_archive = ensure_release()

    def test_ctan_and_tds_archives_contain_installable_files(self):
        with zipfile.ZipFile(self.archive) as ctan:
            ctan_names = set(ctan.namelist())
            mode = ctan.getinfo(
                "pdfannex-paperless/pdfannex-resolver-paperless"
            ).external_attr >> 16
            self.assertTrue(mode & 0o111, "CTAN resolver is not marked executable")
        for name in (
            "pdfannex-paperless/README.md",
            "pdfannex-paperless/LICENSE",
            "pdfannex-paperless/pdfannex-paperless.sty",
            "pdfannex-paperless/pdfannex-resolver-paperless",
            "pdfannex-paperless/pdfannex-paperless-lib.lua",
            "pdfannex-paperless/pdfannex-paperless-doc.tex",
            "pdfannex-paperless/pdfannex-paperless-doc.pdf",
            "pdfannex-paperless/pdfannex-resolver-paperless.1",
        ):
            self.assertIn(name, ctan_names)

        with zipfile.ZipFile(self.tds_archive) as tds:
            names = set(tds.namelist())
            for name in (
                "tex/latex/pdfannex-paperless/pdfannex-paperless.sty",
                "scripts/pdfannex-paperless/pdfannex-resolver-paperless",
                "scripts/pdfannex-paperless/pdfannex-paperless-lib.lua",
                "doc/latex/pdfannex-paperless/pdfannex-paperless-doc.pdf",
                "doc/man/man1/pdfannex-resolver-paperless.1",
            ):
                self.assertIn(name, names)
            mode = tds.getinfo(
                "scripts/pdfannex-paperless/pdfannex-resolver-paperless"
            ).external_attr >> 16
            self.assertTrue(mode & 0o111, "resolver script is not marked executable")
            # Every installed file lives in this package's own directories, so
            # it cannot collide with pdfannex-docstore or other adapters.
            for name in names:
                if not name.endswith("/"):
                    self.assertIn("paperless", name)

    def test_archives_carry_no_template_leftovers_or_test_secrets(self):
        stale = re.compile(rb"fixture|FIXTURE|adapter-lib|PDFANNEX_FIXTURE|"
                           rb"fake-token|paperless\.invalid|includedoc")
        for archive in (self.archive, self.tds_archive):
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():
                    self.assertNotIn("testsupport", name)
                    self.assertFalse(name.endswith((".lock", ".jsonl", ".pyc")), name)
                    if name.endswith(".pdf"):
                        continue
                    data = z.read(name)
                    self.assertIsNone(stale.search(data), f"{archive.name}:{name}")

    def test_manual_overflow_fails_packaging(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            for name in BUILD_INPUTS:
                source = HERE / name
                target = project / name
                if source.is_dir():
                    ignore = shutil.ignore_patterns("*.pdf") if name == "ctan" else None
                    shutil.copytree(source, target, ignore=ignore)
                else:
                    shutil.copy2(source, target)
            manual = project / "ctan/pdfannex-paperless-doc.tex"
            manual.write_text(manual.read_text().replace(
                r"\end{document}",
                r"\noindent\hbox to 1pt{This line intentionally overflows.}" "\n"
                r"\end{document}"))
            result = run(["make", "package"], project, os.environ.copy(), check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("manual has content overflowing", result.stderr)
            self.assertFalse((project / "pdfannex-paperless-ctan.zip").exists())

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in ("mktexlsr", "unzip", "zipinfo")),
        "TDS installer tools missing",
    )
    def test_piped_latest_installer_installs_and_upgrades(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            bindir = work / "bin"
            bindir.mkdir()
            curl = bindir / "curl"
            curl.write_text(
                "#!/bin/sh\n"
                "if [ \"${FAIL_DOWNLOAD:-}\" = 1 ]; then exit 1; fi\n"
                "case \"$4\" in\n"
                "  */pdfannex-paperless.tds.zip) cp \"$TEST_ARCHIVE\" \"$3\" ;;\n"
                "  */install-texmfhome-tds.sh) cp \"$TEST_INSTALLER\" \"$3\" ;;\n"
                "  *) exit 1 ;;\n"
                "esac\n"
            )
            curl.chmod(0o755)
            env = os.environ.copy()
            env.update(
                PATH=f"{bindir}{os.pathsep}{env['PATH']}",
                TEXMFHOME=str(work / "texmf"),
                TEST_ARCHIVE=str(self.tds_archive),
                TEST_INSTALLER=str(HERE / "scripts/install-texmfhome-tds.sh"),
            )
            script = (HERE / "scripts/install-latest.sh").read_text()
            provide_core(work / "texmf")

            def install(changes=None):
                return subprocess.run(
                    ["bash", "-s", "--", "--yes"], input=script, cwd=work,
                    env={**env, **(changes or {})}, capture_output=True, text=True,
                )

            env["FAIL_DOWNLOAD"] = "1"
            result = install()
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((work / "texmf/tex/latex/pdfannex-paperless").exists())
            del env["FAIL_DOWNLOAD"]

            result = install()
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = work / "texmf/tex/latex/pdfannex-paperless/pdfannex-paperless.sty"
            current = installed.read_bytes()

            # Make it look like an older release that had one more file.
            installed.write_bytes(b"old")
            dropped = installed.with_name("dropped.sty")
            dropped.write_bytes(b"old")
            manifest = work / "texmf/.pdfannex-tds-manifests/pdfannex-paperless.files"
            with manifest.open("a") as file:
                file.write("tex/latex/pdfannex-paperless/dropped.sty\n")

            corrupt = work / "corrupt.zip"
            corrupt.write_bytes(self.tds_archive.read_bytes()[:1000])
            for problem in ({"FAIL_DOWNLOAD": "1"}, {"TEST_ARCHIVE": str(corrupt)}):
                with self.subTest(problem=problem):
                    result = install(problem)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(installed.read_bytes(), b"old")

            result = install()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(installed.read_bytes(), current)
            self.assertFalse(dropped.exists())

    def install_in_terminal(self, work, answers, **extra):
        """Pipes the script into bash on a new terminal and answers its prompts.

        `answers` is a list of (prompt, keys). Returns what the terminal showed
        and the exit status. Archive downloads are replaced; other curl calls run.
        """
        import pty
        import select
        import time
        bindir = work / "bin"
        bindir.mkdir(exist_ok=True)
        (bindir / "curl").write_text(
            "#!/bin/sh\n"
            "echo \"$@\" >> \"$CURL_LOG\"\n"
            "case \"$4\" in\n"
            "  */pdfannex-paperless.tds.zip) cp \"$TEST_ARCHIVE\" \"$3\" ;;\n"
            "  */install-texmfhome-tds.sh) cp \"$TEST_INSTALLER\" \"$3\" ;;\n"
            f"  *) exec {shutil.which('curl')} \"$@\" ;;\n"
            "esac\n")
        (bindir / "less").write_text("#!/bin/sh\ncat > /dev/null\n")
        for tool in ("curl", "less"):
            (bindir / tool).chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PDFANNEX_", "XDG_CONFIG"))}
        env.update(
            PATH=f"{bindir}{os.pathsep}{env['PATH']}", HOME=str(work),
            TEXMFHOME=str(work / "texmf"), TEST_ARCHIVE=str(self.tds_archive),
            TEST_INSTALLER=str(HERE / "scripts/install-texmfhome-tds.sh"),
            CURL_LOG=str(work / "curl.log"), NO_PROXY="127.0.0.1", no_proxy="127.0.0.1", **extra)
        provide_core(work / "texmf")
        terminal, child = pty.openpty()
        # The leader of a new session gets the first terminal it opens as /dev/tty.
        process = subprocess.Popen(
            ["sh", "-c", 'exec < "$0" > "$0" 2>&1; cat "$1" | bash', os.ttyname(child),
             str(HERE / "scripts/install-latest.sh")],
            cwd=work, env=env, start_new_session=True)
        os.close(child)
        self.addCleanup(os.close, terminal)
        shown, position, waiting = "", 0, list(answers)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            finished = process.poll() is not None
            if select.select([terminal], [], [], 0.2)[0]:
                try:
                    shown += os.read(terminal, 4096).decode(errors="replace")
                except OSError:  # nobody has the terminal open
                    if finished:
                        break
                    time.sleep(0.01)
            elif finished:
                break
            if waiting and waiting[0][0] in shown[position:]:
                position = len(shown)
                os.write(terminal, waiting.pop(0)[1].encode())
        else:
            process.kill()
            self.fail("the installer did not finish:\n" + shown)
        status = process.wait()
        self.assertEqual(waiting, [], shown)
        return shown, status

    def test_installer_names_missing_prerequisites(self):
        script = (HERE / "scripts/install-latest.sh").read_text()
        tools = ("curl", "unzip", "zipinfo", "kpsewhich", "mktexlsr", "texlua")
        core = "nocona71/pdfannex/releases/latest/download/install-latest.sh"
        for absent, version, expected in (
            (("curl", "texlua"), "0.10.0", ["Missing: curl\n", "Missing: texlua (part of TeX Live)"]),
            ((), None, ["Missing: pdfannex 0.9.0 or later", core]),
            ((), "0.8.1", ["Too old: pdfannex 0.8.1", core]),
            ((), "0.9.0", []),
            ((), "0.10.0", []),
            ((), "1.0.0", []),
        ):
            with self.subTest(absent=absent, version=version), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                bindir = work / "bin"
                bindir.mkdir()
                if version:
                    provide_core(work / "texmf", version)
                style = work / "texmf/tex/latex/pdfannex/pdfannex.sty"
                for tool in set(tools) - set(absent):
                    # The download fails, so nothing is installed in any case.
                    (bindir / tool).write_text(
                        f"#!/bin/sh\n[ -f '{style}' ] && echo '{style}'\n" if tool == "kpsewhich"
                        else "#!/bin/sh\nexit 1\n")
                    (bindir / tool).chmod(0o755)
                for tool in ("mktemp", "rm", "sed", "sh"):
                    (bindir / tool).symlink_to(shutil.which(tool))
                result = subprocess.run(
                    [shutil.which("bash"), "-s", "--", "--yes"], input=script, cwd=work,
                    env={"PATH": str(bindir), "HOME": str(work)}, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                for text in expected:
                    self.assertIn(text, result.stderr)
                self.assertEqual("Nothing was changed." in result.stderr, bool(expected), result.stderr)

    INSTALLER_TOOLS = all(shutil.which(t) for t in ("mktexlsr", "unzip", "zipinfo", "curl"))

    @unittest.skipUnless(INSTALLER_TOOLS, "TDS installer tools missing")
    def test_installer_connects_to_the_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            server = FakePaperless(work / "server")
            self.addCleanup(server.close)
            config = work / ".config/pdfannex-paperless/config"
            shown, status = self.install_in_terminal(work, [
                ("as shown? [y/N] ", "y\n"),
                ("server now? [y/N] ", "y\n"),
                ("Server address", server.url + "/\n"),
                ("API token", "wrong\n"),
                ("Try again? [y/N] ", "y\n"),
                ("Server address", server.url + "\n"),
                # A typing mistake, corrected with backspace.
                ("API token", SECRET_TOKEN + "xy\x7f\x7f\n"),
            ])
            self.assertEqual(status, 0, shown)
            self.assertIn("The server rejected the token. Nothing was saved.", shown)
            self.assertIn("Connected.", shown)
            self.assertIn("*" * len(SECRET_TOKEN + "xy") + "\b \b" * 2, shown)
            self.assertNotIn(SECRET_TOKEN, shown)
            self.assertNotIn(SECRET_TOKEN, (work / "curl.log").read_text())
            self.assertEqual(config.read_text(), f"url = {server.url}\ntoken = {SECRET_TOKEN}\n")
            self.assertEqual(config.stat().st_mode & 0o777, 0o600)

            # An upgrade neither asks again nor touches the file.
            before = config.stat().st_mtime_ns
            shown, status = self.install_in_terminal(work, [("as shown? [y/N] ", "y\n")])
            self.assertEqual(status, 0, shown)
            self.assertNotIn("server now?", shown)
            self.assertEqual(config.stat().st_mtime_ns, before)

    @unittest.skipUnless(INSTALLER_TOOLS, "TDS installer tools missing")
    def test_installer_explains_the_connection_when_declined(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shown, status = self.install_in_terminal(
                work, [("as shown? [y/N] ", "y\n"), ("server now? [y/N] ", "\n")])
            self.assertEqual(status, 0, shown)
            self.assertIn("#connect-to-your-server", shown)
            self.assertFalse((work / ".config").exists())
            for address, token, reason in (
                ("ftp://x", "t", "must look like"),
                ("http://127.0.0.1:1", "t", "refused the connection"),
                ("http://127.0.0.1:1", "", "token is empty"),
            ):
                with self.subTest(reason=reason):
                    shown, status = self.install_in_terminal(work, [
                        ("as shown? [y/N] ", "y\n"), ("server now? [y/N] ", "y\n"),
                        ("Server address", address + "\n"), ("API token", token + "\n"),
                        ("Try again? [y/N] ", "n\n")])
                    self.assertEqual(status, 0, shown)
                    self.assertIn(reason, shown)
                    self.assertFalse((work / ".config").exists())

    @unittest.skipUnless(CAN_INSTALL_TEST, "TeX/curl tools missing")
    def test_installed_adapter_works_with_cli_and_locked_rebuild(self):
        for adapter_format in ("tds", "ctan"):
            with self.subTest(adapter_format=adapter_format):
                self.exercise_installed_adapter(adapter_format)

    def exercise_installed_adapter(self, adapter_format):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            texmf = work / "texmf"
            bindir = work / "bin"
            scripts = texmf / "scripts"
            cli_scripts = scripts / "pdfannex"
            adapter_scripts = scripts / "pdfannex-paperless"
            for directory in (bindir, cli_scripts):
                directory.mkdir(parents=True, exist_ok=True)
            adapter_scripts.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(self.tds_archive) as archive:
                archive.extractall(texmf)
            with zipfile.ZipFile(self.core_tds_archive) as archive:
                archive.extractall(texmf)

            if adapter_format == "ctan":
                with zipfile.ZipFile(self.archive) as archive:
                    archive.extractall(work / "ctan")
                package = work / "ctan/pdfannex-paperless"
                tex_dir = texmf / "tex/latex/pdfannex-paperless"
                tex_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(package / "pdfannex-paperless.sty", tex_dir)
                for name in ("pdfannex-resolver-paperless", "pdfannex-paperless-lib.lua"):
                    shutil.copy2(package / name, adapter_scripts)

            for script in (cli_scripts / "pdfannex", adapter_scripts / "pdfannex-resolver-paperless"):
                script.chmod(script.stat().st_mode | 0o111)
                (bindir / script.name).symlink_to(script)
            texlua = shutil.which("texlua")
            (bindir / "texlua").symlink_to(texlua)

            env = dict(
                os.environ,
                HOME=str(work),
                TEXMFHOME=str(texmf),
                TEXMFVAR=str(work / "texmf-var"),
                TEXMFCONFIG=str(work / "texmf-config"),
                PATH=f"{bindir}:{os.environ['PATH']}",
            )
            env.pop("TEXINPUTS", None)
            self.assertEqual(
                run(["kpsewhich", "pdfannex.sty"], work, env).stdout.strip(),
                str(texmf / "tex/latex/pdfannex/pdfannex.sty"),
            )
            self.assertEqual(
                run(["kpsewhich", "pdfannex-paperless.sty"], work, env).stdout.strip(),
                str(texmf / "tex/latex/pdfannex-paperless/pdfannex-paperless.sty"),
            )

            # Paperless-ngx is represented by a simulated server on a loopback port.
            fake = FakePaperless(work / "paperless")
            env.update(fake.server_env())
            env["PATH"] = os.pathsep.join([str(bindir), os.environ["PATH"]])
            make_pdf(work, "rev1", "FIRST", env)
            fake.add_version(1339, 1, (work / "rev1.pdf").read_bytes())
            make_pdf(work, "rev2", "LATEST", env)
            fake.add_version(1339, 2, (work / "rev2.pdf").read_bytes())
            make_pdf(work, "a", "ALPHA", env)
            (work / "host.tex").write_text(HOST_TEX)
            run([str(bindir / "pdfannex"), "init"], work, env)
            run(["pdflatex", "-interaction=nonstopmode", "host.tex"], work, env, check=False)
            prepared = run([str(bindir / "pdfannex"), "prepare", "host.tex"], work, env)
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            lock = json.loads((work / "pdfannex.lock").read_text())
            self.assertEqual(
                lock["sources"]["pdfannex://paperless/1339"]["resolved"],
                "pdfannex://paperless/1339?version=2",
            )
            self.assertIn("pdfannex://file/a.pdf", lock["sources"])

            if CAN_LATEXMK_TEST:
                automated_projects = []
                rc = run(
                    ["kpsewhich", "-format=texmfscripts", "pdfannex_latexmkrc"],
                    work,
                    env,
                ).stdout.strip()
                self.assertTrue(rc, "installed latexmk integration file not found")
                latexmkrc = (
                    "my $pdfannex_rc = `kpsewhich -format=texmfscripts "
                    "pdfannex_latexmkrc`;\n"
                    "$pdfannex_rc =~ s/\\r?\\n\\z//;\n"
                    "die \"pdfannex latexmk integration not found\\n\" "
                    "unless $pdfannex_rc && -f $pdfannex_rc;\n"
                    "require $pdfannex_rc;\n"
                )
                for index, (flag, engine) in enumerate(LATEXMK_TEST_ENGINES):
                    automated = work / f"automated-Über space-{engine}"
                    automated.mkdir()
                    output_dir = automated
                    project_latexmkrc = latexmkrc
                    use_cli_rc = engine == "lualatex"
                    if use_cli_rc:
                        project_latexmkrc = None
                    if index == 0:
                        output_dir = automated / "build"
                        output_dir.mkdir()
                        project_latexmkrc = "$out_dir = 'build';\n" + latexmkrc
                    automated_projects.append(
                        (flag, automated, output_dir, use_cli_rc)
                    )
                    for name, text in (
                        ("a1", "FIRSTANNEX"),
                        ("a3", "THIRDANNEX"),
                        ("local", "LOCALANNEX"),
                    ):
                        make_pdf(automated, name, text, env)
                    if project_latexmkrc is not None:
                        (automated / ".latexmkrc").write_text(project_latexmkrc)
                    (automated / "host.tex").write_text(SHOWCASE_TEX)
                    latexmk_command = [
                        "latexmk",
                        flag,
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "host.tex",
                    ]
                    if use_cli_rc:
                        latexmk_command[1:1] = ["-r", rc]
                    built = run(
                        latexmk_command,
                        automated,
                        env,
                        check=False,
                    )
                    self.assertEqual(
                        built.returncode, 0, built.stdout + built.stderr
                    )
                    self.assertIn("Run number 2", built.stdout)
                    self.assertTrue((automated / "pdfannex.lock").is_file())
                    prepared = run(
                        [str(bindir / "pdfannex"), "verify", "host.tex"],
                        automated,
                        env,
                    )
                    self.assertIn("pdfannex: verify ok", prepared.stdout)
                    text = run(
                        ["pdftotext", str(output_dir / "host.pdf"), "-"],
                        automated,
                        env,
                    ).stdout
                    self.assertIn("LATEST", text)
                    for expected in (
                        "FIRSTANNEX",
                        "THIRDANNEX",
                        "LOCALANNEX",
                        "First",
                        "Third",
                        "Framed",
                        "Locally supplied appendix",
                        "Project memo from Paperless-ngx",
                    ):
                        self.assertIn(expected, text)
                    self.assertRegex(
                        text,
                        r"The local appendix is\s+Annex 4 on page \d+\.",
                    )
                    self.assertRegex(
                        text,
                        r"The current project memo is\s+Annex 5 on page \d+\.",
                    )

                broken = work / "broken"
                broken.mkdir()
                (broken / ".latexmkrc").write_text(latexmkrc)
                (broken / "missing.tex").write_text(
                    r"""\documentclass{article}
\usepackage{pdfannex-paperless}
\begin{document}
\includepaperless{999999}{Missing}
\end{document}
"""
                )
                failed = run(
                    [
                        "latexmk",
                        "-pdf",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "missing.tex",
                    ],
                    broken,
                    env,
                    check=False,
                )
                self.assertNotEqual(failed.returncode, 0)
                self.assertIn("resource-not-found", failed.stdout + failed.stderr)

            # Offline: the Paperless-ngx server is gone.
            fake.close()
            fake.clear_calls()
            (work / "a.pdf").unlink()
            if CAN_LATEXMK_TEST:
                for flag, automated, output_dir, use_cli_rc in automated_projects:
                    for name in ("a1.pdf", "a3.pdf", "local.pdf"):
                        (automated / name).unlink()
                    for suffix in (
                        ".aux",
                        ".fdb_latexmk",
                        ".fls",
                        ".log",
                        ".out",
                        ".pdf",
                    ):
                        (output_dir / f"host{suffix}").unlink(missing_ok=True)
                    latexmk_command = [
                        "latexmk",
                        flag,
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "host.tex",
                    ]
                    if use_cli_rc:
                        latexmk_command[1:1] = ["-r", rc]
                    offline = run(
                        latexmk_command,
                        automated,
                        env,
                        check=False,
                    )
                    self.assertEqual(
                        offline.returncode, 0, offline.stdout + offline.stderr
                    )
                    text = run(
                        ["pdftotext", str(output_dir / "host.pdf"), "-"],
                        automated,
                        env,
                    ).stdout
                    self.assertIn("LATEST", text)
                    for expected in (
                        "FIRSTANNEX",
                        "THIRDANNEX",
                        "LOCALANNEX",
                        "First",
                        "Third",
                        "Framed",
                        "Locally supplied appendix",
                        "Project memo from Paperless-ngx",
                    ):
                        self.assertIn(expected, text)
                    self.assertRegex(
                        text,
                        r"The local appendix is\s+Annex 4 on page \d+\.",
                    )
                    self.assertRegex(
                        text,
                        r"The current project memo is\s+Annex 5 on page \d+\.",
                    )

            (work / "host.aux").unlink(missing_ok=True)
            (work / "host.pdf").unlink(missing_ok=True)
            run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "host.tex"], work, env)
            extracted = run(["pdftotext", "host.pdf", "-"], work, env).stdout
            self.assertIn("LATEST", extracted)
            self.assertIn("ALPHA", extracted)
            self.assertEqual(fake.calls(), [])


class ReleaseConfiguration(unittest.TestCase):
    def test_release_please_writes_version_and_date(self):
        config = json.loads((HERE / ".release-please-config.json").read_text())
        package = config["packages"]["."]
        self.assertEqual(package["date-format"], "%Y/%m/%d")
        self.assertIn("pdfannex-paperless.sty", package["extra-files"])
        version = (HERE / "VERSION").read_text().split()[0]
        self.assertRegex(
            (HERE / "pdfannex-paperless.sty").read_text(),
            r"\\ProvidesPackage\{pdfannex-paperless\}\[\d{4}/\d{2}/\d{2} v" + re.escape(version)
            + r" .*x-release-please-version-date\n")

    def test_release_is_published_after_its_files_are_attached(self):
        config = json.loads((HERE / ".release-please-config.json").read_text())
        self.assertTrue(config["draft"])
        # Without the tag, Release Please cannot find a draft release again.
        self.assertTrue(config["force-tag-creation"])
        text = (HERE / ".github/workflows/ctan-release.yml").read_text()
        self.assertLess(text.index("gh release upload"), text.index("--draft=false"))


if __name__ == "__main__":
    unittest.main()
