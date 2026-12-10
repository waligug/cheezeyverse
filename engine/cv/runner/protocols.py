"""What the runner needs from the other pieces."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

StepKind = Literal["preseason", "regular", "playoffs", "offseason"]


@dataclass(frozen=True)
class Step:
    key: str
    kind: str
    days: int
    leagues: tuple[str, ...]
    days_left: dict = field(default_factory=dict)
    label: str = ""
    kinds: dict = field(default_factory=dict)
    league_days: dict = field(default_factory=dict)

    def kind_for(self, league: str) -> str:
        return self.kinds.get(league, self.kind)

    def days_for(self, league: str) -> int:
        return self.league_days.get(league, self.days)

    def to_json(self) -> dict:
        return {"key": self.key, "kind": self.kind, "days": self.days,
                "leagues": list(self.leagues), "days_left": dict(self.days_left), "label": self.label,
                "kinds": dict(self.kinds), "league_days": dict(self.league_days)}

    @classmethod
    def from_json(cls, data: dict) -> "Step":
        return cls(data["key"], data["kind"], data["days"], tuple(data["leagues"]),
                   dict(data.get("days_left") or {}), data.get("label", ""),
                   dict(data.get("kinds") or {}), dict(data.get("league_days") or {}))


@dataclass
class LeagueResult:
    league: str
    save_name: str
    days_simmed: int = 0
    seconds: float = 0.0
    html_dir: str | None = None
    applied_ids: list = field(default_factory=list)


@dataclass
class ApplyResult:
    applied: list
    failed: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Change:
    id: str
    kind: str
    payload: dict


class SeasonAdapter(Protocol):
    def next_step(self, leagues: tuple[str, ...]) -> Step | None:
        """What the calendar says to do now, or None when nothing is due."""

    def record_step(self, step: Step, results: dict[str, LeagueResult]) -> None:
        """Store the outcome (idempotent per step.key) and advance the calendar."""


class Store(Protocol):
    def pending_changes(self, league: str) -> list[Change]:
        """New players for reserve seats, tree nodes, training, sliders, card effects."""

    def mark_applied(self, league: str, change_ids: list[str]) -> None: ...


class SaveWriter(Protocol):
    def apply(self, save_dir: Path, league: str, changes: list[Change]) -> "list[str] | ApplyResult":
        """Write and verify; a change that cannot be written is reported in ApplyResult.failed."""


class RosterGuard(Protocol):
    def protect(self, save_dir: Path, league: str, when: str, before_write=None) -> dict:
        """Undo what the game's AI did to friends and reserve seats; returns {"failed": [...], ...}."""


class Exporter(Protocol):
    def export(self, step: Step, results: dict[str, LeagueResult], out_dir: Path) -> list[Path]:
        """Write site JSON (universe.json, standings, players...) into out_dir."""


class Publisher(Protocol):
    def publish(self, message: str) -> None: ...


class Notifier(Protocol):
    def emit(self, kind: str, **payload: Any) -> None: ...


class GameDriver(Protocol):
    active: str | None

    def ensure_running(self) -> None: ...
    def load(self, save_name: str) -> None: ...
    def run_phase(self, kind: str, days: int = 0, days_left: int | None = None, on_day=None,
                  league: str | None = None) -> int: ...
    def save(self) -> Path: ...
    def export_html(self) -> Path: ...
    def close(self, force: bool = False) -> None: ...
