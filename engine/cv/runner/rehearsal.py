"""Test runs on save copies: the next step of each league comes from the day its save sits on, and nothing is
written outside CV_DATA_DIR (no Supabase, no site, no player changes). The driver, journal, backups, saves and
HTML export are the real ones."""
from __future__ import annotations

import json
from dataclasses import replace

from ..adapters import leagueclock as lc
from ..config import DEFAULT_LEAGUES, REPO
from ..season.calendar import regular_days
from .adapters import NullExporter, NullStore, NullWriter, Services
from .daily import EXIT_OK, run_daily
from .notify import EventLog
from .protocols import Step

PHASES = ("preseason", "regular", "playoffs", "offseason")
LIVE_SAVES = {name for _, name in DEFAULT_LEAGUES}


class RehearsalSeason:
    def __init__(self, config, read_day=None, log=print):
        self.config, self.log = config, log
        self.path = config.data_dir / "rehearsal.json"
        self.read_day = read_day or (lambda key: lc.read_day(config.save_dir(key) / "league.dat"))

    def load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"sims": 0, "last": {}, "history": []}

    def store(self, data) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=1), encoding="utf-8")

    def plan_league(self, key, last):
        day = self.read_day(key)
        phase = lc.phase_at(day)
        if phase is None:
            raise RuntimeError(f"{key}: its save is on day {day}, outside the measured calendar")
        if phase == "offseason" and last == "offseason":
            phase = "preseason"
        if phase == "regular":
            playoff = lc.read_clock(self.config, key).get("first_playoff") or lc.FIRST_PLAYOFF
            left = playoff - day
            if left > 0:
                return phase, regular_days(self.config, left), left, day
            phase = "playoffs"
        days = {"preseason": lc.PRESEASON_DAYS, "playoffs": lc.PLAYOFF_DAYS}.get(phase, 0)
        return phase, days, days, day

    def next_step(self, leagues):
        data = self.load()
        plans = {k: self.plan_league(k, data["last"].get(k)) for k in leagues}
        kind = min((p[0] for p in plans.values()), key=PHASES.index)
        acting = tuple(k for k in leagues if kind == "offseason" or plans[k][0] != "offseason")
        number = data["sims"] + 1
        days = max(plans[k][1] for k in acting)
        days_on = {k: plans[k][3] for k in acting}
        self.log(f"rehearsal sim {number}: " + ", ".join(f"{k} day {days_on[k]} {plans[k][0]} {plans[k][1]}d"
                                                           for k in acting))
        return Step(f"rehearsal-{number:03d}-{kind}", kind, days, acting, {k: plans[k][2] for k in acting},
                    f"rehearsal {number} {kind}", {k: plans[k][0] for k in acting},
                    {k: plans[k][1] for k in acting})

    def record_step(self, step, results):
        data = self.load()
        if any(row["step"] == step.key for row in data["history"]):
            return
        data["sims"] += 1
        for key in step.leagues:
            result = results.get(key)
            data["last"][key] = step.kind_for(key)
            data["history"].append({"step": step.key, "league": key, "kind": step.kind_for(key),
                                    "planned": step.days_for(key), "simmed": getattr(result, "days_simmed", 0),
                                    "seconds": getattr(result, "seconds", 0.0), "day_after": self.read_day(key)})
        self.store(data)


def refusal(config) -> str | None:
    live = sorted(l.save_name for l in config.leagues if l.save_name in LIVE_SAVES)
    if live:
        return f"rehearse runs on save copies only; CV_LEAGUES names live saves {live}"
    if config.data_dir.resolve() == (REPO / "var").resolve():
        return "rehearse needs its own CV_DATA_DIR (a scratch folder), not the live var folder"
    return None


def services(config, game, season=None) -> Services:
    config = replace(config, publish=False)
    return Services(config, season or RehearsalSeason(config), NullStore(), NullWriter(), NullExporter(),
                    EventLog(config.events_path), game, None, None)


def rehearse(svc: Services, sims: int, log=print, sleep=None) -> int:
    extra = {"sleep": sleep} if sleep else {}
    for number in range(sims):
        code = run_daily(svc, force=True, log=log, **extra)
        if code != EXIT_OK:
            log(f"rehearsal stopped after {number} sims (exit {code})")
            return code
    history = svc.season.load()["history"] if hasattr(svc.season, "load") else []
    for row in history[-3 * sims:]:
        log(json.dumps(row))
    return EXIT_OK


__all__ = ["RehearsalSeason", "rehearse", "refusal", "services"]
