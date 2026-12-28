#!/usr/bin/env python3
"""Run the resolver against a real, disposable Paperless-ngx in Docker.

usage: live_paperless.py PAPERLESS_VERSION      (for example 2.20.0, 3.6.3 or latest)

Starts the server, uploads a generated PDF, on 3.0 and later adds a second
file version, merges documents in both ways, and checks resolve and status
against docs/paperless-api-contract.md.
Everything is removed afterwards. Needs docker, texlua and curl.
"""

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
RESOLVER = HERE / "pdfannex-resolver-paperless"
SOURCE = "pdfannex://paperless/"


def make_pdf(text):
    """A valid one-page PDF with real text, so Paperless-ngx can consume it."""
    stream = f"BT /F1 24 Tf 72 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n"
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % xref


def check(condition, message, detail=""):
    if not condition:
        raise AssertionError(f"{message}: {detail}")
    print(f"  ok  {message}")


class Server:
    def __init__(self, version):
        self.password = secrets.token_hex(16)
        self.env = dict(os.environ, PAPERLESS_VERSION=version, LIVE_PASSWORD=self.password,
                        LIVE_SECRET=secrets.token_hex(24))
        self.compose = ["docker", "compose", "-p", "pdfannex-live-" + secrets.token_hex(4),
                        "-f", str(HERE / ".github/live/compose.yml")]
        self.token = None
        self.release = None  # what "latest" turned out to be

    def start(self):
        subprocess.run([*self.compose, "up", "--detach", "--wait", "--quiet-pull"],
                       env=self.env, check=True)
        port = subprocess.check_output([*self.compose, "port", "paperless", "8000"],
                                       env=self.env, text=True).strip().rsplit(":", 1)[-1]
        self.url = f"http://127.0.0.1:{port}"
        self.token = self.api("/api/token/", json.dumps(
            {"username": "live-test", "password": self.password}).encode())["token"]

    def stop(self):
        subprocess.run([*self.compose, "down", "--volumes", "--timeout", "2"], env=self.env)

    def logs(self):
        subprocess.run([*self.compose, "logs", "--tail", "60", "paperless"], env=self.env)

    def api(self, path, data=None, content_type="application/json"):
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = "Token " + self.token
        if data is not None:
            headers["Content-Type"] = content_type
        with urlopen(Request(self.url + path, data=data, headers=headers), timeout=30) as answer:
            self.release = answer.headers.get("X-Version", self.release)
            return json.load(answer)

    def upload(self, path, name, pdf):
        boundary = secrets.token_hex(16)
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
                f'filename="{name}.pdf"\r\nContent-Type: application/pdf\r\n\r\n').encode()
        return self.api(path, body + pdf + f"\r\n--{boundary}--\r\n".encode(),
                        "multipart/form-data; boundary=" + boundary)

    def wait_for(self, probe, what):
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            value = probe()
            if value:
                return value
            time.sleep(1)
        raise TimeoutError(what)


class Resolver:
    def __init__(self, server, root):
        self.server = server
        self.env = {**os.environ, "HOME": str(root), "PDFANNEX_PAPERLESS_URL": server.url,
                    "PDFANNEX_PAPERLESS_TOKEN": server.token,
                    "PDFANNEX_PAPERLESS_STAGING": str(root / "staging")}

    def call(self, operation, source, **fields):
        request = {"id": "x", "source": source, **fields}
        run = subprocess.run(
            ["texlua", str(RESOLVER)], env=self.env, capture_output=True, text=True, timeout=120,
            input=json.dumps({"protocolVersion": 1, "operation": operation, "requests": [request]}))
        if self.server.token in run.stdout + run.stderr:
            raise AssertionError("the token appears in the resolver's output")
        return json.loads(run.stdout)["results"][0]

    def fetch(self, source):
        result = self.call("resolve", source)
        if "error" in result:
            raise AssertionError(f"{source}: {result['error']}")
        return result["resolved"], Path(result["artifact"]["path"]).read_bytes()


def exercise_merges(server, resolver, doc):
    def documents():
        return {d["id"] for d in server.api("/api/documents/?page_size=100")["results"]}

    def add(name):
        before = documents()
        server.upload("/api/documents/post_document/", name, make_pdf(name))
        return server.wait_for(lambda: next(iter(documents() - before), None), name + " consumed")

    def lost(number):
        return resolver.call("resolve", f"{SOURCE}{number}").get("error", {}).get("message", "")

    def post(path, **body):
        return server.api(path, json.dumps(body).encode())

    first, second = add("Merged one"), add("Merged two")
    before = documents()
    post("/api/documents/merge/", documents=[first, second], delete_originals=True)
    server.wait_for(lambda: first not in documents(), "originals deleted")
    merged = (documents() - before).pop()
    hint = f"document {merged} may contain its pages"
    check("is in the trash" in lost(first) and hint in lost(first), "a document in the trash is explained",
          lost(first))
    post("/api/trash/", action="empty", documents=[first, second])
    server.wait_for(lambda: "in the trash" not in lost(first), "trash emptied")
    check("has been deleted" in lost(first) and hint in lost(first), "a deleted document is explained",
          lost(first))

    source = f"{SOURCE}{merged}"
    resolved, data = resolver.fetch(source)
    try:
        post("/api/documents/merge_as_versions/", documents=[merged, doc], root_document_id=doc)
    except HTTPError as error:
        if error.code not in (404, 405):
            raise
        print("  --  this release has no \"Merge as versions\"")
        return
    server.wait_for(lambda: merged not in documents(), "merged as a version")
    check(resolver.fetch(source) == (resolved, data), "a document merged as a version keeps its file")
    check(resolver.call("status", source, resolved=resolved, lockedSha256=hashlib.sha256(data).hexdigest())
          .get("state") == "up-to-date", "and its status is up-to-date")


def exercise(server, version, root):
    first = make_pdf("First revision")
    server.upload("/api/documents/post_document/", "invoice", first)
    doc = server.wait_for(lambda: server.api("/api/documents/")["results"], "document consumed")[0]["id"]
    source = f"{SOURCE}{doc}"
    resolver = Resolver(server, root)
    versioned = not version.startswith("2.")

    resolved, data = resolver.fetch(source)
    digest = hashlib.sha256(data).hexdigest()
    check(resolved == (f"{source}?version={doc}" if versioned else source),
          "a new document resolves " + ("to its version" if versioned else "without a version"), resolved)
    check(resolver.call("status", source, resolved=resolved, lockedSha256=digest)
          .get("state") == "up-to-date", "status is up-to-date")
    check(resolver.call("status", source, resolved=resolved, lockedSha256="0" * 64)
          .get("state") == "update-available", "status notices different bytes")
    check(resolver.call("resolve", SOURCE + "999999").get("error", {}).get("code")
          == "resource-not-found", "a missing document is reported")

    if not versioned:
        code = resolver.call("resolve", f"{source}?version={doc}").get("error", {}).get("code")
        check(code == "unsupported-server", "an explicit version is refused", code)
    else:
        server.upload(f"/api/documents/{doc}/update_version/", "invoice-2", make_pdf("Second revision"))
        newest = server.wait_for(
            lambda: next((v["id"] for v in server.api(f"/api/documents/{doc}/")["versions"]
                          if v["id"] != doc), None), "second version consumed")
        check(resolver.call("status", source, resolved=resolved, lockedSha256=digest)
              .get("state") == "update-available", "status notices the new version")
        now, new_data = resolver.fetch(source)
        check(now == f"{source}?version={newest}", "the source resolves to the new version", now)
        check(new_data != data, "the new version has different bytes")
        pinned, old_data = resolver.fetch(f"{source}?version={doc}")
        check(old_data == data, "the first version is restored byte for byte", pinned)

        exercise_merges(server, resolver, doc)

    resolver.env["PDFANNEX_PAPERLESS_TOKEN"] = "wrong"
    code = resolver.call("resolve", source).get("error", {}).get("code")
    check(code == "authentication-required", "a wrong token is reported", code)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    version = sys.argv[1]
    server = Server(version)
    try:
        server.start()
        print(f"Paperless-ngx {version}")
        with tempfile.TemporaryDirectory() as root:
            exercise(server, version, Path(root))
    except (AssertionError, TimeoutError, HTTPError, subprocess.CalledProcessError):
        server.logs()
        raise
    finally:
        server.stop()
    print(f"OK: the resolver works with Paperless-ngx {version} (server reports {server.release})")


if __name__ == "__main__":
    main()
