"""Calls the private ZenGM runner (node dist/run.mjs) with a day's games and returns its box scores."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


class SimError(RuntimeError):
    pass


def sim_dir(config=None):
    found = os.environ.get("CV_SIM_DIR")
    if found:
        return Path(found)
    return Path(getattr(config, "data_dir", "var")) / "sim-zengm"


class NodeRunner:
    def __init__(self, folder, node="node", timeout=600):
        self.script = Path(folder) / "dist" / "run.mjs"
        self.node, self.timeout = node, timeout

    def __call__(self, payload, script=None):
        script = script or self.script
        if not script.exists():
            raise SimError(f"the ZenGM runner is not built: {script} is missing (run setup.sh in the sim repo)")
        done = subprocess.run([self.node, str(script)], input=json.dumps(payload), capture_output=True, text=True,
                              timeout=self.timeout)
        if done.returncode != 0:
            raise SimError(f"the ZenGM runner failed ({done.returncode}): {done.stderr.strip()[-800:]}")
        return json.loads(done.stdout)

    def contests(self, payload):
        return self(payload, self.script.parent / "contests.mjs")


LINE_KEYS = {"min": "min", "pts": "pts", "fg": "fgm", "fga": "fga", "tp": "tpm", "tpa": "tpa", "ft": "ftm",
             "fta": "fta", "orb": "oreb", "ast": "ast", "stl": "stl", "blk": "blk", "tov": "tov", "pf": "pf",
             "pm": "pm", "gs": "gs"}


def line_of(stat):
    line = {out: stat.get(src, 0) for src, out in LINE_KEYS.items()}
    line["reb"] = stat.get("orb", 0) + stat.get("drb", 0)
    line["played"] = (stat.get("min", 0) or 0) > 0
    line["min"] = round(line["min"])
    return line
