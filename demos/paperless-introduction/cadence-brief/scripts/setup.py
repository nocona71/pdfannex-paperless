import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(os.environ["CADENCE_BRIEF_DIR"]).resolve().parents[1] / "desktop"))
from demo_setup import start  # noqa: E402

start({"cv": ("Curriculum Vitae", 2)})
