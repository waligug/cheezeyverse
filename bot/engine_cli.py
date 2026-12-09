from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config

ACTIONS = {"pause": "pause", "resume": "resume", "now": "now", "log": "status"}
TIMEOUT_SECONDS = {"now": 45}


def run_engine(cfg: Config, action: str, runner=subprocess.run) -> tuple[bool, str]:
    sub = ACTIONS.get(action)
    if sub is None:
        return False, f"Unknown action {action}."
    script = Path(cfg.engine_dir) / "run.py"
    if not script.is_file():
        return False, f"Engine not found at {script}."
    try:
        done = runner([cfg.python, str(script), sub], cwd=str(script.parent.parent), capture_output=True,
                      text=True, timeout=TIMEOUT_SECONDS.get(action, 30))
    except subprocess.TimeoutExpired:
        return False, f"engine {sub} timed out."
    except OSError as exc:
        return False, f"Could not start the engine: {exc}"
    out = (done.stdout or "") + (done.stderr or "")
    return done.returncode == 0, out.strip()
