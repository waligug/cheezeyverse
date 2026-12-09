"""Durable record of one run, so a killed run is repaired instead of repeated.

Why it exists (v1 lesson): spends were written into league.dat first and marked applied in the
store second, so a crash between them applied them twice on the next run. Here a league's store
write happens only after its save is proven and journaled, and every stage is marked before and
after it runs. Missing journal is clean; an unreadable one is never clean.

Per-league stages, in order: backup, apply, prepared, sim, save, html, record.
Run stages: exported, season_recorded, notified, published.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .protocols import Step

LEAGUE_STAGES = ("backup", "apply", "prepared", "sim", "save", "html", "record")
RUN_STAGES = ("exported", "season_recorded", "notified", "published")
STARTED, DONE = "started", "done"


class JournalCorrupt(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=1)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


class Journal:
    def __init__(self, path: Path, data: dict):
        self.path, self.data = Path(path), data

    @classmethod
    def create(cls, path: Path, step: Step, run_id: str) -> "Journal":
        data = {"run_id": run_id, "started_at": _now(), "step": step.to_json(),
                "attempts": 0, "leagues": {k: {} for k in step.leagues}, "run": {}, "failures": []}
        journal = cls(path, data)
        journal.save()
        return journal

    @classmethod
    def load(cls, path: Path) -> "Journal | None":
        """None when there is no journal. Raises JournalCorrupt when there is one and it is bad."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, UnicodeError) as exc:
            raise JournalCorrupt(f"{path}: {type(exc).__name__}") from exc
        if not isinstance(data, dict) or not {"run_id", "step", "leagues"} <= set(data):
            raise JournalCorrupt(f"{path}: not a run journal")
        return cls(path, data)

    @property
    def step(self) -> Step:
        return Step.from_json(self.data["step"])

    def started_epoch(self) -> float:
        return datetime.fromisoformat(self.data["started_at"]).timestamp()

    def save(self) -> None:
        write_atomic(self.path, self.data)

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def _scope(self, league: str | None) -> dict:
        return self.data["run"] if league is None else self.data["leagues"].setdefault(league, {})

    def state(self, stage: str, league: str | None = None) -> str | None:
        entry = self._scope(league).get(stage)
        return entry["state"] if entry else None

    def info(self, stage: str, league: str | None = None) -> dict:
        return dict(self._scope(league).get(stage) or {})

    def begin(self, stage: str, league: str | None = None, **info) -> None:
        self._scope(league)[stage] = {"state": STARTED, "at": _now(), **info}
        self.save()

    def done(self, stage: str, league: str | None = None, **info) -> None:
        entry = self._scope(league).get(stage) or {}
        self._scope(league)[stage] = {**entry, "state": DONE, "done_at": _now(), **info}
        self.save()

    def reset(self, *stages: str, league: str | None = None) -> None:
        for stage in stages:
            self._scope(league).pop(stage, None)
        self.save()

    def is_done(self, stage: str, league: str | None = None) -> bool:
        return self.state(stage, league) == DONE

    def attempt(self) -> int:
        self.data["attempts"] += 1
        self.save()
        return self.data["attempts"]

    def fail(self, error: str) -> None:
        self.data["failures"].append({"at": _now(), "attempt": self.data["attempts"], "error": error})
        self.save()

    def finished(self) -> bool:
        return all(self.is_done(s) for s in RUN_STAGES)


def league_plan(journal: Journal, league: str, current_mark, prepared_mark) -> str:
    """What to do with one league when resuming. current_mark and prepared_mark are the
    (mtime, size) of its league.dat now and as it was right after changes were applied.

    skip             recorded; nothing left to do
    record_only      saved and proven; only the store/season writes remain. Never re-sim.
    fresh            nothing was applied yet and the file is untouched: carry on from the start
    reapply          apply or the prepared copy was cut short: restore the pre-run backup, apply again
    sim              apply is proven and league.dat is exactly as apply left it: sim it
    restore_and_sim  a save was in flight, or the file is not what apply left: restore the prepared
                     copy and sim again. Safe because nothing was recorded for the lost sim.
    """
    if journal.is_done("record", league):
        return "skip"
    if journal.is_done("save", league):
        return "record_only"
    if journal.state("save", league) == STARTED:
        return "restore_and_sim"
    if journal.state("apply", league) is None:
        return "fresh"
    if not (journal.is_done("apply", league) and journal.is_done("prepared", league)):
        return "reapply"
    if current_mark is not None and current_mark == prepared_mark:
        return "sim"
    return "restore_and_sim"
