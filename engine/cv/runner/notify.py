"""The runner never calls Discord. It appends events to a JSONL file; the bot tails it.

One JSON object per line: {"id": "e<ns>", "ts": iso, "kind": ..., "channel": "results"|"ops", ...}.
`id` strictly increases within a machine, so the bot stores the last id it posted. Lines under
PIPE_BUF are appended atomically, so the background publisher may emit too. Kinds used:
run_started, sim_done, preseason_done, playoffs_done, offseason_done (results);
run_failed, run_repaired, publish_failed, backup_done, paused (ops).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

OPS_KINDS = {"run_failed", "run_repaired", "publish_failed", "backup_done", "paused", "run_started"}


class EventLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._last_ns = 0

    def emit(self, kind: str, **payload) -> dict:
        self._last_ns = max(time.time_ns(), self._last_ns + 1)
        event = {"id": f"e{self._last_ns}", "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "kind": kind, "channel": "ops" if kind in OPS_KINDS else "results", **payload}
        line = json.dumps(event, separators=(",", ":"), default=str) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
        return event

    def read(self, after_id: str | None = None) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        events = [json.loads(line) for line in lines if line.strip()]
        if after_id is None:
            return events
        return [e for e in events if int(e["id"][1:]) > int(after_id[1:])]
