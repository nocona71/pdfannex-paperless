"""Start a disposable Paperless-ngx and desktop, and archive three fictional documents."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.request import Request, urlopen
import uuid

brief = Path(os.environ["CADENCE_BRIEF_DIR"])
run = Path(os.environ["CADENCE_RUN_DIR"])
state = run / "paperless-state.json"
project = "cadence-demo-" + uuid.uuid4().hex[:16]
password = secrets.token_hex(16)
settings = {"project": project}
fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as stream:
    json.dump(settings, stream)

env = dict(os.environ, CADENCE_DEMO_PASSWORD=password, CADENCE_DEMO_SECRET=secrets.token_hex(24),
           COMPOSE_PROFILES="desktop")
compose = ["docker", "compose", "-p", project, "-f", str(brief / "compose.yml")]
subprocess.run(compose + ["up", "--detach", "--build", "--wait"], env=env, check=True)
port = subprocess.check_output(compose + ["port", "paperless", "8000"], env=env, text=True)
url = "http://127.0.0.1:" + port.strip().rsplit(":", 1)[-1]

work = run / "documents"
work.mkdir()
for name, pages in (("invoice", 2), ("contract", 1), ("delivery", 1), ("delivery-corrected", 1)):
    (work / f"{name}.tex").write_text((brief / "templates" / f"{name}.tex").read_text())
    subprocess.run(["latexmk", "-norc", "-pdf", "-interaction=batchmode", "-halt-on-error", f"{name}.tex"],
                   cwd=work, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    info = subprocess.check_output(["pdfinfo", f"{name}.pdf"], cwd=work, text=True)
    if int(info.split("Pages:")[1].split()[0]) != pages:
        raise RuntimeError(f"Unexpected page count for {name}")


def request(endpoint, data=None, token=None, content_type="application/json"):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Token " + token
    if data is not None:
        headers["Content-Type"] = content_type
    with urlopen(Request(url + endpoint, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


token = request("/api/token/", json.dumps({"username": "cadence", "password": password}).encode())["token"]
titles = {"invoice": "Furniture invoice", "contract": "Service contract", "delivery": "Delivery note"}
for name, title in titles.items():
    boundary = "cadence-" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"title\"\r\n\r\n{title}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{name}.pdf\"\r\n"
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + (work / f"{name}.pdf").read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request("/api/documents/post_document/", body, token, "multipart/form-data; boundary=" + boundary)

deadline = time.monotonic() + 180
while True:
    found = {item["title"]: item["id"] for item in request("/api/documents/", token=token)["results"]}
    if all(title in found for title in titles.values()):
        break
    if time.monotonic() > deadline:
        raise TimeoutError("Paperless did not finish processing the fictional documents")
    time.sleep(2)
settings["documents"] = {name: found[title] for name, title in titles.items()}
state.write_text(json.dumps(settings), encoding="utf-8")
