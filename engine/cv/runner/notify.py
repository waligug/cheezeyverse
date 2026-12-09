"""The runner never calls Discord. It appends events to a JSONL file; the bot tails it (bot/EVENTS.md).

One JSON object per line: {"id", "type", "at", "payload"}. Ids that are not given are "e<ns>", strictly
increasing on one machine, and a line is one write under PIPE_BUF so the background publisher may emit
too. Ids built from the sim (for example "s1-regular-03:recap") make a re-emit after a crash harmless,
because the bot skips ids it has handled.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


class EventLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._last_ns = 0

    def emit(self, type: str, _id: str | None = None, **payload) -> dict:
        self._last_ns = max(time.time_ns(), self._last_ns + 1)
        event = {"id": _id or f"e{self._last_ns}", "type": type,
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "payload": payload}
        line = json.dumps(event, separators=(",", ":"), default=str) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
        return event

    def read(self) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        return [json.loads(line) for line in lines if line.strip()]

    def ids(self) -> set[str]:
        return {event["id"] for event in self.read()}
