"""Loads the season, store, writer, guard and exporter lazily from "module:attr" names (CV_SEASON and so on)."""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import Config
from .notify import EventLog
from .protocols import Change, LeagueResult, Step

REQUIRED = ("season",)
OPTIONAL = ("store", "save_writer", "guard", "exporter")


class NotConfigured(RuntimeError):
    pass


def load_object(spec: str, config: Config) -> Any:
    module_name, _, attr = spec.partition(":")
    if not module_name or not attr:
        raise NotConfigured(f"{spec!r} is not 'module:attr'")
    try:
        target = getattr(importlib.import_module(module_name), attr)
    except (ImportError, AttributeError) as exc:
        raise NotConfigured(f"cannot load {spec!r}: {exc}") from exc
    return target(config) if callable(target) else target


class NullStore:
    def pending_changes(self, league: str) -> list[Change]:
        return []

    def mark_applied(self, league: str, change_ids: list[str]) -> None:
        pass


class NullWriter:
    def apply(self, save_dir: Path, league: str, changes: list[Change]) -> list[str]:
        if changes:
            raise NotConfigured("there are pending changes but no save writer is configured")
        return []


class NullGuard:
    def protect(self, save_dir: Path, league: str, when: str, before_write=None) -> dict:
        return {}


class NullExporter:
    def export(self, step: Step, results: dict[str, LeagueResult], out_dir: Path) -> list[Path]:
        return []


NULLS = {"store": NullStore, "save_writer": NullWriter, "guard": NullGuard, "exporter": NullExporter}


@dataclass
class Services:
    config: Config
    season: Any
    store: Any
    writer: Any
    exporter: Any
    events: EventLog
    game: Any
    spawn_publish: Any = None
    guard: Any = None


def resolve(config: Config, strict: bool = True) -> dict:
    """strict (the daily default) refuses to run when any piece is unset."""
    found, missing = {}, []
    for name in REQUIRED + OPTIONAL:
        spec = config.adapters.get(name, "")
        if spec:
            found[name] = load_object(spec, config)
        elif name == "guard" and getattr(config, "engine", "") == "zengm":
            # The roster guard repairs FBPB3 saves (its AI cuts friends); ZenGM has no such saves, so its default
            # is off by design and a strict daily run must not refuse it as "not configured".
            found[name] = NullGuard()
        elif name in REQUIRED or strict:
            missing.append(f"CV_{name.upper()}")
        else:
            found[name] = NULLS[name]()
    if missing:
        raise NotConfigured("not configured: " + ", ".join(missing))
    return found
