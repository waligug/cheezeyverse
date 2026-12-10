from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..config import Config
from .journal import Journal, JournalCorrupt, write_atomic


class RunnerState:
    def __init__(self, path: Path):
        self.path = Path(path)

    def read(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def update(self, **values) -> None:
        write_atomic(self.path, {**self.read(), **values})


def local_now(config: Config, now: datetime | None = None) -> datetime:
    """The run clock: config.timezone (America/Chicago unless CV_TZ says otherwise), never the Windows zone.
    Needs the tzdata package on Windows."""
    from zoneinfo import ZoneInfo
    zone = ZoneInfo(config.timezone or "America/Chicago")
    return now.astimezone(zone) if now and now.tzinfo else (now.replace(tzinfo=zone) if now else datetime.now(zone))


def today_string(config: Config, now: datetime | None = None) -> str:
    return local_now(config, now).date().isoformat()


def run_is_due(config: Config, now: datetime | None = None) -> bool:
    """True from run_hour:00 Chicago until midnight, when today's run has not succeeded yet."""
    local = local_now(config, now)
    done = RunnerState(config.state_path).read().get("last_success_date")
    return local.hour >= config.run_hour and done != local.date().isoformat()


def is_paused(config: Config) -> bool:
    return config.pause_path.exists()


def pause(config: Config, reason: str = "") -> None:
    config.pause_path.parent.mkdir(parents=True, exist_ok=True)
    config.pause_path.write_text(reason or "paused", encoding="utf-8")


def resume(config: Config) -> None:
    try:
        config.pause_path.unlink()
    except FileNotFoundError:
        pass


def status(config: Config, lock_busy: bool) -> dict:
    out = {"paused": is_paused(config), "save_lock_busy": lock_busy,
           "leagues": {l.key: l.save_name for l in config.leagues},
           "adapters": {k: v or "(unset)" for k, v in config.adapters.items()},
           "fast_paths": config.fast_paths, "state": RunnerState(config.state_path).read()}
    try:
        journal = Journal.load(config.journal_path)
    except JournalCorrupt as exc:
        out["journal"] = {"corrupt": str(exc)}
        return out
    if journal is None:
        out["journal"] = None
    else:
        out["journal"] = {"run_id": journal.data["run_id"], "step": journal.data["step"]["key"],
                          "attempts": journal.data["attempts"], "finished": journal.finished(),
                          "leagues": {k: {s: v["state"] for s, v in stages.items()}
                                      for k, stages in journal.data["leagues"].items()},
                          "run": {s: v["state"] for s, v in journal.data["run"].items()},
                          "last_failure": (journal.data["failures"] or [None])[-1]}
    return out
