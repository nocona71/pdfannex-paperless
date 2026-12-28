"""Test helpers: a simulated Paperless-ngx REST API on a loopback port.

`FakePaperless` serves the GET endpoints the resolver uses, shaped after
the Paperless-ngx 2.20, 3.0 and 3.6 sources (docs/paperless-api-contract.md),
and builds an environment that points the resolver at it. The environment
always sets URL and token, so a developer's own configuration is never used.
Anything the resolver should not ask for is answered with HTTP 400.

Settings, changed with `set()`:
  server    "3" (file versions, SHA-256, API 9 and 10) or
            "2" (no file versions, MD5, API 9 only)
  api       API versions to accept instead of the server's own
  checksum  "md5" or "sha256" instead of the server's own
  fail      {"status": 503, "on": ["detail", "metadata", "download", "root", "search"]}
  sleep     seconds before answering
  download  "ok", "invalid-pdf", "truncated", "empty" or "html"
  detail, metadata   raw text to return instead of the JSON
"""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time
from urllib.parse import parse_qs, urlsplit

FAKE_TOKEN = "fake-token-SHOULD-NEVER-APPEAR"
SERVERS = {"3": {"api": ["9", "10"], "checksum": "sha256"},
           "2": {"api": ["9"], "checksum": "md5"}}


def pdf_bytes(text):
    """A small, structurally plausible PDF (header and final %%EOF)."""
    return (b"%PDF-1.4\n% " + text.encode() + b"\n1 0 obj<<>>endobj\n"
            b"trailer<<>>\n%%EOF\n")


def isolated_path():
    dirs = []
    for tool in ("texlua", "pdflatex", "pdftotext", "kpsewhich", "latexmk", "l3build", "curl"):
        found = shutil.which(tool)
        if found and str(Path(found).parent) not in dirs:
            dirs.append(str(Path(found).parent))
    system = os.environ["PATH"].split(os.pathsep) if os.name == "nt" else ["/usr/bin", "/bin"]
    return os.pathsep.join([*dirs, *system])


def system_env():
    """The rest of the environment on Windows, where PowerShell depends on
    much of it; empty elsewhere."""
    if os.name != "nt":
        return {}
    return {k: v for k, v in os.environ.items() if not k.startswith(("PDFANNEX_", "XDG_"))}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body=b"", **headers):
        # Error bodies carry the token: tests prove the resolver never echoes them.
        if status >= 400:
            body = json.dumps({"detail": f"error for {FAKE_TOKEN}"}).encode()
        try:
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass  # the resolver gave up, as the timeout and size tests intend

    def do_GET(self):
        fake = self.server.fake
        state = fake.state
        url = urlsplit(self.path)
        query = {k: v[-1] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        match = re.fullmatch(re.escape(fake.prefix) + r"/api/documents/(\d+)/(|metadata/|download/|root/)",
                             url.path)
        action = {"": "detail", "metadata/": "metadata", "download/": "download",
                  "root/": "root"}[match[2]] if match else "unknown"
        if url.path == fake.prefix + "/api/documents/" and "original_filename__icontains" in query:
            action = "search"
        accept = re.fullmatch(r"application/json; version=(\d+)", self.headers.get("Accept", ""))
        api = accept[1] if accept else None
        fake.log.append({"action": action, "id": match[1] if match else None,
                         "version": query.get("version"), "api": api, "path": self.path})
        server = SERVERS[state["server"]]
        time.sleep(state.get("sleep", 0))
        if self.headers.get("Authorization") != f"Token {FAKE_TOKEN}":
            return self.answer(401)
        if url.path == fake.prefix + "/api/documents/" and query == {"page_size": "1", "fields": "id"}:
            return self.answer(200, b'{"count":1,"results":[{"id":1339}]}')
        if action == "search":
            if set(query) != {"original_filename__icontains", "original_filename__iendswith",
                              "fields", "page_size"} or not api:
                return self.answer(400)
            fail = state.get("fail")
            if fail and action in fail.get("on", [action]):
                return self.answer(fail["status"])
            found = [{"id": int(i), "original_file_name": name}
                     for i, name in state["names"].items() if i in state["documents"]
                     and query["original_filename__icontains"] in name
                     and name.endswith(query["original_filename__iendswith"])]
            return self.answer(200, json.dumps({"count": len(found), "results": found}).encode())
        if not match or not api or set(query) - {"version", "fields"}:
            return self.answer(400)
        if api not in (state.get("api") or server["api"]):
            return self.answer(406)
        fail = state.get("fail")
        if fail and action in fail.get("on", [action]):
            return self.answer(fail["status"], Location="https://elsewhere.invalid/")
        if action == "root":
            # Before 3.0 there is no such address. It also answers for
            # documents in the trash, which the other addresses do not find.
            known = {**{i: i for i in [*state["documents"], *state["trash"]]}, **state["moved"]}
            if state["server"] == "2" or match[1] not in known:
                return self.answer(404)
            return self.answer(200, json.dumps({"root_id": int(known[match[1]])}).encode())
        doc = state["documents"].get(match[1])
        if not doc:
            return self.answer(404)
        if state.get(action) and action != "download":
            return self.answer(200, state[action].encode())
        # Newest first; the first entry is what the server serves by default.
        order = [doc["current"], *sorted((v for v in doc["versions"] if v != doc["current"]),
                                         key=int, reverse=True)]
        if action == "detail":
            if query.get("fields") != "id,versions":
                return self.answer(400)
            body = {"id": int(match[1])}
            if state["server"] != "2":
                body["versions"] = [{"id": int(v), "is_root": v == match[1]} for v in order]
            return self.answer(200, json.dumps(body).encode())
        # Servers without file versions ignore the unknown parameter.
        vid = order[0] if state["server"] == "2" else query.get("version", order[0])
        if vid not in doc["versions"]:
            return self.answer(404)
        version = doc["versions"][vid]
        data = Path(version["pdf"]).read_bytes()
        if action == "metadata":
            digest = hashlib.new(state.get("checksum") or server["checksum"], data).hexdigest()
            archived = version.get("archived", True)
            # The checksum that must not be used is wrong on purpose.
            wrong = "0" * len(digest)
            return self.answer(200, json.dumps({
                "has_archive_version": archived,
                "archive_checksum": version.get("checksum", digest) if archived else None,
                "original_checksum": wrong if archived else version.get("checksum", digest),
            }).encode())
        self.answer(200, {"ok": data, "invalid-pdf": b"not a PDF\n",
                          "truncated": data[: len(data) // 2], "empty": b"",
                          "html": b"<!DOCTYPE html><html><body>login</body></html>\n",
                          }[state.get("download", "ok")])


class FakePaperless:
    prefix = "/paperless"  # a sub-path, as behind a reverse proxy

    def __init__(self, root):
        self.root = Path(root)
        self.pdfs = self.root / "paperless-files"
        self.pdfs.mkdir(parents=True, exist_ok=True)
        self.staging = self.root / "staging"
        self.state = {"server": "3", "documents": {}, "trash": {}, "moved": {}, "names": {}}
        self.log = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.httpd.fake = self
        self.host = f"127.0.0.1:{self.httpd.server_port}"
        self.url = f"http://{self.host}{self.prefix}"
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05},
                         daemon=True).start()

    def close(self):
        """Stops the server: later requests are refused."""
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    def add_version(self, doc_id, version_id, data, current=True, **overrides):
        """Overrides: archived=False (no archive file) and checksum."""
        path = self.pdfs / f"{doc_id}-{version_id}.pdf"
        path.write_bytes(data)
        doc = self.state["documents"].setdefault(
            str(doc_id), {"current": str(version_id), "versions": {}})
        doc["versions"][str(version_id)] = {"pdf": str(path), **overrides}
        if current:
            doc["current"] = str(version_id)
        return path

    def merge_as_version(self, doc_id, root_id, current=True):
        """What "Merge as versions" does: the document's id becomes a version id."""
        doc = self.state["documents"].pop(str(doc_id))
        root = self.state["documents"][str(root_id)]
        root["versions"][str(doc_id)] = doc["versions"][str(doc_id)]
        if current:
            root["current"] = str(doc_id)
        self.state["moved"][str(doc_id)] = str(root_id)

    def move_to_trash(self, doc_id):
        self.state["trash"][str(doc_id)] = self.state["documents"].pop(str(doc_id))

    def set(self, **values):
        self.state.update(values)

    def server_env(self):
        """Only what points the resolver at this server."""
        return {
            "HOME": str(self.root),
            "APPDATA": str(self.root / ".config"),  # Windows; the same file as HOME gives
            "PDFANNEX_PAPERLESS_URL": self.url,
            "PDFANNEX_PAPERLESS_TOKEN": FAKE_TOKEN,
            "PDFANNEX_PAPERLESS_STAGING": str(self.staging),
            "NO_PROXY": "127.0.0.1",
            "no_proxy": "127.0.0.1",
        }

    def env(self, **extra):
        env = {**system_env(), "PATH": isolated_path(), **self.server_env()}
        env.update({k: str(v) for k, v in extra.items()})
        return env

    def calls(self, *actions):
        return [c for c in self.log if not actions or c["action"] in actions]

    def clear_calls(self):
        self.log.clear()
