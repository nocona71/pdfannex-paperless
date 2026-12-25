"""Test helpers: a fake Paperless-ngx reached only through testsupport/bin/pngx.

`FakePaperless` keeps the fake pngx client's JSON state in a temporary directory and
builds an environment whose PATH contains the fake pngx, texlua and basic
system tools, but never the directory of a real pngx installation.
"""

import json
import os
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
FAKE_BIN = HERE / "bin"
SECRET_TOKEN = "fake-token-SHOULD-NEVER-APPEAR"
SECRET_URL = "http://paperless.invalid:8000"


def pdf_bytes(text):
    """A small, structurally plausible PDF (header and final %%EOF)."""
    return (b"%PDF-1.4\n% " + text.encode() + b"\n1 0 obj<<>>endobj\n"
            b"trailer<<>>\n%%EOF\n")


def without_real_pngx(path):
    """PATH entries that do not contain a pngx executable."""
    keep = [d for d in path.split(os.pathsep)
            if d and d != str(FAKE_BIN) and not (Path(d) / "pngx").exists()]
    return os.pathsep.join(keep)


def isolated_path(extra=()):
    dirs = [str(FAKE_BIN), *map(str, extra)]
    for tool in ("texlua", "pdflatex", "pdftotext", "kpsewhich", "latexmk", "l3build"):
        found = shutil.which(tool)
        if found and str(Path(found).parent) not in dirs:
            dirs.append(str(Path(found).parent))
    dirs += ["/usr/bin", "/bin"]
    real = shutil.which("pngx", path=os.pathsep.join(dirs[1:]))
    if real:
        raise RuntimeError(f"a real pngx is reachable on the test PATH: {real}")
    return os.pathsep.join(dirs)


class FakePaperless:
    def __init__(self, root):
        self.root = Path(root)
        self.pdfs = self.root / "paperless-files"
        self.pdfs.mkdir(parents=True, exist_ok=True)
        self.state_file = self.root / "fake-pngx-state.json"
        self.log_file = self.root / "fake-pngx-calls.jsonl"
        self.staging = self.root / "staging"
        self.state = {"version": "0.12.0", "checksum": "sha256", "documents": {}}
        self.save()

    def save(self):
        self.state_file.write_text(json.dumps(self.state))

    def add_version(self, doc_id, version_id, data, current=True, **overrides):
        path = self.pdfs / f"{doc_id}-{version_id}.pdf"
        path.write_bytes(data)
        doc = self.state["documents"].setdefault(str(doc_id), {"current": version_id, "versions": {}})
        doc["versions"][str(version_id)] = {"pdf": str(path), **overrides}
        if current:
            doc["current"] = version_id
        self.save()
        return path

    def set(self, **values):
        self.state.update(values)
        self.save()

    def env(self, **extra):
        env = {
            "PATH": isolated_path(),
            "HOME": str(self.root),
            "FAKE_PNGX_STATE": str(self.state_file),
            "FAKE_PNGX_LOG": str(self.log_file),
            "PNGX_URL": SECRET_URL,
            "PNGX_TOKEN": SECRET_TOKEN,
            "PDFANNEX_PAPERLESS_STAGING": str(self.staging),
        }
        env.update({k: str(v) for k, v in extra.items()})
        return env

    def calls(self):
        if not self.log_file.exists():
            return []
        return [json.loads(line) for line in self.log_file.read_text().splitlines()]

    def clear_calls(self):
        self.log_file.unlink(missing_ok=True)
