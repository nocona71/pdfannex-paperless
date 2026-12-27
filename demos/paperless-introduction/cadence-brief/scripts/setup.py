import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import uuid


brief = Path(os.environ["CADENCE_BRIEF_DIR"])
run = Path(os.environ["CADENCE_RUN_DIR"])
for package in ("pdfannex.sty", "pdfannex-paperless.sty"):
    result = subprocess.run(["kpsewhich", package], stdout=subprocess.DEVNULL, check=False)
    if result.returncode:
        raise RuntimeError(f"Required TeX package not found: {package}")
state = run / "paperless-state.json"
project = "cadence-demo-" + uuid.uuid4().hex[:16]
password = secrets.token_hex(16)
secret = secrets.token_hex(24)
settings = {"project": project, "password": password, "secret": secret}
fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as stream:
    json.dump(settings, stream)

env = dict(os.environ, CADENCE_DEMO_PASSWORD=password, CADENCE_DEMO_SECRET=secret,
           COMPOSE_PROFILES="desktop")
compose = ["docker", "compose", "-p", project, "-f", str(brief / "compose.yml")]
subprocess.run(compose + ["up", "--detach", "--build", "--wait"], env=env, check=True)
subprocess.run(compose + ["exec", "-T", "desktop", "sh", "-c",
                          "xdpyinfo >/dev/null && kpsewhich pdfannex.sty >/dev/null "
                          "&& kpsewhich pdfannex-paperless.sty >/dev/null "
                          "&& latexmk -v >/dev/null && command -v xpdf >/dev/null"],
               env=env, check=True)
port = subprocess.check_output(compose + ["port", "paperless", "8000"], env=env, text=True).strip().rsplit(":", 1)[-1]
url = "http://127.0.0.1:" + port

work = run / "paperless-project"
work.mkdir()
cv = work / "cv.tex"
shutil.copyfile(brief / "templates" / "elara-cv.tex", cv)
subprocess.run(["latexmk", "-pdf", "-outdir=.", "-interaction=batchmode", "-halt-on-error", cv.name],
               cwd=work, check=True, stdout=subprocess.DEVNULL)
cv_pages = next(
    line.split()[-1] for line in subprocess.check_output(
        ["pdfinfo", "cv.pdf"], cwd=work, text=True,
    ).splitlines() if line.startswith("Pages:")
)
if cv_pages != "2":
    raise RuntimeError(f"Expected a two-page fictional CV, got {cv_pages} pages")


def request(endpoint, data=None, token=None, content_type="application/json"):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Token " + token
    if data is not None:
        headers["Content-Type"] = content_type
    with urlopen(Request(url + endpoint, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


auth = json.dumps({"username": "cadence", "password": password}).encode()
token = request("/api/token/", auth)["token"]
boundary = "cadence-" + uuid.uuid4().hex
body = (
    f"--{boundary}\r\nContent-Disposition: form-data; name=\"title\"\r\n\r\n"
    f"Elara Moonbrook CV\r\n--{boundary}\r\n"
    "Content-Disposition: form-data; name=\"document\"; filename=\"cv.pdf\"\r\n"
    "Content-Type: application/pdf\r\n\r\n"
).encode() + (work / "cv.pdf").read_bytes() + f"\r\n--{boundary}--\r\n".encode()
result = request("/api/documents/post_document/", body, token, "multipart/form-data; boundary=" + boundary)
task = result if isinstance(result, str) else result["task_id"]
deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    response = request("/api/tasks/?" + urlencode({"task_id": task}), token=token)
    tasks = response if isinstance(response, list) else response["results"]
    match = next((item for item in tasks if item.get("task_id") == task), None)
    if match and match.get("status", "").upper() == "FAILURE":
        raise RuntimeError("Paperless failed to process the fictional CV")
    if match and match.get("status", "").upper() == "SUCCESS":
        break
    time.sleep(2)
else:
    raise TimeoutError("Paperless did not finish processing the fictional CV")

response = request("/api/documents/?" + urlencode({"title_search": "Elara Moonbrook CV"}), token=token)
docs = response if isinstance(response, list) else response["results"]
matches = [item["id"] for item in docs if item["title"] == "Elara Moonbrook CV"]
if len(matches) != 1 or not isinstance(matches[0], int):
    raise RuntimeError("Paperless did not return exactly one fictional CV")
document_id = matches[0]
letter = work / "letter.tex"
letter_template = (brief / "templates" / "application-letter.tex").read_text(encoding="utf-8")
document_id_placeholder = "@@PAPERLESS_DOCUMENT_ID@@"
if letter_template.count(document_id_placeholder) != 1:
    raise RuntimeError("Application letter template must contain exactly one Paperless document ID placeholder")
letter.write_text(
    letter_template.replace(document_id_placeholder, str(document_id)),
    encoding="utf-8",
)
config = run / "pngx-config"
config.mkdir(mode=0o700)
build_env = dict(env, XDG_CONFIG_HOME=str(config), PNGX_URL=url, PNGX_TOKEN=token,
                 PDFANNEX_PAPERLESS_URL=url, PDFANNEX_PAPERLESS_TOKEN=token)
subprocess.run(["pdfannex", "init"], cwd=work, env=build_env, check=True)
shutil.copyfile(brief / "templates" / ".latexmkrc", work / ".latexmkrc")
initial_lock = run / "pdfannex-initial.lock"
shutil.copyfile(work / "pdfannex.lock", initial_lock)
os.chmod(initial_lock, 0o644)
build = subprocess.run(
    ["latexmk", letter.name],
    cwd=work, env=build_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    check=False,
)
if build.returncode:
    raise RuntimeError(f"latexmk failed to build the letter (exit {build.returncode})")
if not (work / "letter.pdfannex-requests").exists():
    raise RuntimeError("latexmk integration did not retain the pdfannex request file")
pdf = work / "letter.pdf"
pages = int(subprocess.check_output(
    ["pdfinfo", pdf.name], cwd=work, text=True,
).split("Pages:")[1].splitlines()[0].strip())
if pages != 3:
    raise RuntimeError(f"Expected a three-page letter with a two-page CV, got {pages} pages")
cv_page_one = subprocess.check_output(
    ["pdftotext", "-f", "2", "-l", "2", pdf.name, "-"], cwd=work, text=True,
)
cv_page_two = subprocess.check_output(
    ["pdftotext", "-f", "3", "-l", "3", pdf.name, "-"], cwd=work, text=True,
)
if "Starfall Observatory" not in cv_page_one:
    raise RuntimeError("Generated report does not contain the fictional CV")
if "Selected Work" not in cv_page_two:
    raise RuntimeError("Generated report does not contain the second CV page")
for page in (2, 3):
    text = subprocess.check_output(
        ["pdftotext", "-layout", "-f", str(page), "-l", str(page), pdf.name, "-"],
        cwd=work, text=True,
    )
    page_numbers = re.findall(r"^\s*(\d+)\s*$", text, flags=re.MULTILINE)
    if page_numbers != [str(page)]:
        raise RuntimeError(f"Expected only overall page number {page} on page {page}, got {page_numbers}")
settings.update({"url": url, "documentId": document_id})
state.write_text(json.dumps(settings), encoding="utf-8")
