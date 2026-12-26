"""End-to-end test of installed core and pdfannex-paperless CTAN archives.

Paperless-ngx is represented by the fake pngx from testsupport/; no server is contacted.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "testsupport"))
from fake_paperless import FAKE_BIN, FakePaperless, without_real_pngx  # noqa: E402

PDF_SOURCE = r"\documentclass{article}\pagestyle{empty}\begin{document}%s\end{document}"
HOST_SOURCE = r"""\documentclass{article}\usepackage{pdfannex-paperless}
\begin{document}
\includepaperless[page-style=empty]{1339}{Memo}
\includeannex[page-style=empty]{plain.pdf}{Plain}
\end{document}
"""


def run(command, cwd, env, check=True):
    return subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True, check=check
    )


def make_pdf(work, name, text, env):
    (work / f"{name}.tex").write_text(PDF_SOURCE % text, encoding="utf-8")
    run(["pdflatex", "-interaction=batchmode", f"{name}.tex"], work, env)


def install_archive(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as package:
        for member in package.infolist():
            target = (destination / member.filename).resolve()
            if destination.resolve() not in target.parents:
                raise RuntimeError(f"archive member escapes its destination: {member.filename}")
        package.extractall(destination)


def exercise(core_archive, adapter_archive):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        home = work / "home"
        texmf = home / "texmf"
        bindir = work / "bin"
        unpacked = work / "archives"
        home.mkdir()
        bindir.mkdir()
        install_archive(core_archive, unpacked)
        install_archive(adapter_archive, unpacked)

        core = unpacked / "pdfannex"
        adapter = unpacked / "pdfannex-paperless"
        for source, relative in (
            (core / "pdfannex.sty", "tex/latex/pdfannex/pdfannex.sty"),
            (adapter / "pdfannex-paperless.sty",
             "tex/latex/pdfannex-paperless/pdfannex-paperless.sty"),
            (adapter / "pdfannex-resolver-paperless",
             "scripts/pdfannex-paperless/pdfannex-resolver-paperless"),
            (adapter / "pdfannex-paperless-lib.lua", "scripts/pdfannex-paperless/pdfannex-paperless-lib.lua"),
        ):
            target = texmf / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

        core_scripts = texmf / "scripts/pdfannex"
        core_scripts.mkdir(parents=True, exist_ok=True)
        for script in (core / "scripts/pdfannex").iterdir():
            shutil.copy2(script, core_scripts / script.name)

        cli = core_scripts / "pdfannex"
        resolver = texmf / "scripts/pdfannex-paperless/pdfannex-resolver-paperless"
        for script in (cli, resolver):
            script.chmod(script.stat().st_mode | 0o111)
            (bindir / script.name).symlink_to(script)

        env = dict(
            os.environ,
            HOME=str(home),
            TEXMFHOME=str(texmf),
            TEXMFVAR=str(home / "texmf-var"),
            TEXMFCONFIG=str(home / "texmf-config"),
            PATH=f"{bindir}:{os.environ['PATH']}",
        )
        env.pop("TEXINPUTS", None)
        for name, path in (
            ("pdfannex.sty", texmf / "tex/latex/pdfannex/pdfannex.sty"),
            ("pdfannex-paperless.sty",
             texmf / "tex/latex/pdfannex-paperless/pdfannex-paperless.sty"),
        ):
            found = run(["kpsewhich", name], work, env).stdout.strip()
            if found != str(path):
                raise RuntimeError(f"{name} resolved to {found!r}, expected {str(path)!r}")

        fake = FakePaperless(work / "paperless")
        env.update({k: v for k, v in fake.env().items() if k != "PATH"})
        env["PATH"] = os.pathsep.join([str(bindir), str(FAKE_BIN),
                                       without_real_pngx(os.environ["PATH"])])
        make_pdf(work, "rev1", "FIRST", env)
        fake.add_version(1339, 1, (work / "rev1.pdf").read_bytes())
        make_pdf(work, "rev2", "LATEST", env)
        fake.add_version(1339, 2, (work / "rev2.pdf").read_bytes())
        make_pdf(work, "plain", "ALPHA", env)
        (work / "host.tex").write_text(HOST_SOURCE, encoding="utf-8")
        run([str(bindir / "pdfannex"), "init"], work, env)
        run(["pdflatex", "-interaction=nonstopmode", "host.tex"], work, env, check=False)
        prepared = run([str(bindir / "pdfannex"), "prepare", "host.tex"], work, env)
        if prepared.returncode:
            raise RuntimeError(prepared.stderr)
        lock = json.loads((work / "pdfannex.lock").read_text(encoding="utf-8"))
        if lock["sources"]["pdfannex://paperless/1339"]["resolved"] != (
            "pdfannex://paperless/1339?version=2"
        ):
            raise RuntimeError("adapter did not lock the latest document revision")
        if "pdfannex://file/plain.pdf" not in lock["sources"]:
            raise RuntimeError("CLI did not lock the local PDF source")

        # Offline: no pngx at all for the locked rebuild.
        env["PATH"] = os.pathsep.join([str(bindir), without_real_pngx(os.environ["PATH"])])
        env["PDFANNEX_PAPERLESS_PNGX"] = str(work / "no-pngx")
        fake.clear_calls()
        (work / "plain.pdf").unlink()
        (work / "host.aux").unlink(missing_ok=True)
        (work / "host.pdf").unlink(missing_ok=True)
        run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "host.tex"], work, env)
        run([str(bindir / "pdfannex"), "verify", "host.tex"], work, env)
        text = run(["pdftotext", "host.pdf", "-"], work, env).stdout
        for expected in ("LATEST", "ALPHA"):
            if expected not in text:
                raise RuntimeError(f"locked rebuild output is missing {expected!r}")
        if fake.calls():
            raise RuntimeError("the locked rebuild called pngx")


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: e2e_ctan.py <pdfannex-ctan.zip> <pdfannex-paperless-ctan.zip>")
    exercise(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    print("OK: core and pdfannex-paperless CTAN archives pass the installed locked-build test")


if __name__ == "__main__":
    main()
