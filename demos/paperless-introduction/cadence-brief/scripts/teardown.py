import json
import os
from pathlib import Path
import re
import subprocess


brief = Path(os.environ["CADENCE_BRIEF_DIR"])
state = Path(os.environ["CADENCE_RUN_DIR"]) / "paperless-state.json"
if state.exists():
    settings = json.loads(state.read_text(encoding="utf-8"))
    if not re.fullmatch(r"cadence-demo-[0-9a-f]{16}", settings["project"]):
        raise RuntimeError("Refusing to remove an unrecognized Compose project")
    # compose.yml requires both variables, but "down" does not use their values.
    env = dict(os.environ, CADENCE_DEMO_PASSWORD="unused", CADENCE_DEMO_SECRET="unused",
               COMPOSE_PROFILES="desktop")
    subprocess.run(["docker", "compose", "-p", settings["project"], "-f", str(brief / "compose.yml"),
                    "down", "--volumes", "--remove-orphans"], env=env, check=True)
    for resource, args in (
        ("containers", ["ps", "-aq"]),
        ("networks", ["network", "ls", "-q"]),
        ("volumes", ["volume", "ls", "-q"]),
    ):
        remaining = subprocess.check_output(
            ["docker", *args, "--filter", f"label=com.docker.compose.project={settings['project']}"],
            text=True,
        ).strip()
        if remaining:
            raise RuntimeError(f"Compose teardown left {resource} for project {settings['project']}")
    state.unlink()
(Path(os.environ["CADENCE_RUN_DIR"]) / "pdfannex-initial.lock").unlink(missing_ok=True)
