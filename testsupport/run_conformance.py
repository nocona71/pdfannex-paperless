#!/usr/bin/env python3
"""Run conformance.py against the resolver against the simulated server.

Seeds document 1339 and leaves 999999 absent, as the handoff's acceptance
command describes, without reaching any real Paperless-ngx server.
"""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from fake_paperless import FakePaperless, pdf_bytes  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    fake = FakePaperless(tmp)
    fake.add_version(1339, 1654, pdf_bytes("conformance"))
    run = subprocess.run(
        [sys.executable, str(ROOT / "conformance.py"), str(ROOT / "pdfannex-resolver-paperless"),
         "paperless", "pdfannex://paperless/1339", "pdfannex://paperless/999999"],
        cwd=tmp, env=fake.env())
    fake.close()
    sys.exit(run.returncode)
