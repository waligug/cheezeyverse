"""The first universe, read from the three saves."""
from __future__ import annotations

import json
from datetime import datetime

from ..codec import LeagueDat, POTENTIALS, RATINGS
from ..season.calendar import CalendarState
from ..season.constants import POTENTIAL_OF
from ..season.populate import populate
from ..season.contracts import seed_contracts
from .teams import team_rows

RESERVE_CEILING = 15
AGE_FLOOR = {"prep": 14, "college": 18, "pro": 22}
TENDENCIES = ("3pUsage", "Fouling")


def is_reserve(player):
    return max(player.values[k] for k in RATINGS if k not in TENDENCIES) <= RESERVE_CEILING


def seat_record(player):
    v = player.values
    return {"fid": player.id, "name": player.name, "first": player.first, "last": player.last, "dob": player.dob,
            "height": v["Height"], "weight": v["Weight"], "claimed_by": None}


def team_record(row, league):
    return {"id": row["id"], "league": league, "city": row["city"], "nickname": row["nickname"],
            "name": f"{row['city']} {row['nickname']}", "abbr": row["abbrev"], "color": row["color"],
            "division": row["division"], "prestige": 50, "wins": 0, "losses": 0}


def read_league(uni, league, path, rows, year):
    lg = LeagueDat.open(path)
    ids = [t["id"] for t in rows[league]]
    uni["slots"][league] = {tid: [] for tid in ids}
    for p in lg.players:
        if p.team < 1 or p.team > len(ids):
            continue
        tid, v = ids[p.team - 1], p.values
        if is_reserve(p):
            uni["slots"][league][tid].append(seat_record(p))
            continue
        age = year - v["BirthYear"]
        pid = f"a_{league}_{p.id}"
        uni["players"][pid] = {
            "id": pid, "name": p.name, "friend": False, "status": "active", "level": league, "team": tid,
            "age": age, "class_year": max(1, min(4, age - AGE_FLOOR[league] + 1)) if league != "pro" else v["Exp"] + 1,
            "pos": {1: "C", 2: "PF", 3: "SF", 4: "SG", 5: "PG"}.get(v["Position"], "SF"), "points": 0, "history": [],
            "height": v["Height"], "weight": v["Weight"],
            "ratings": {k: v[k] for k in RATINGS if k not in TENDENCIES}, "tendencies": {k: v[k] for k in TENDENCIES},
            "potentials": {POTENTIAL_OF[r]: v[POTENTIAL_OF[r]] for r in POTENTIAL_OF}}
    return lg.season_day()


def fbpb3_save(config, key):
    """Where FBPB3 keeps a league, whichever engine runs now (ZenGM copies its rosters from here once)."""
    return config.docs_dir / "leaguedata" / config.league(key).save_name / "league.dat"


def save_year(config):
    for league in reversed(config.leagues):
        path = fbpb3_save(config, league.key)
        day = LeagueDat.open(path).season_day() if path.exists() else None
        if day:
            return day[1]
    return datetime.now().year


def new_universe(config, rows=None, seed="cv"):
    """FBPB3: read the three saves. ZenGM: start fresh, every team filled with generated players."""
    rows = rows or team_rows(config.repo)
    fresh = getattr(config, "engine", "fbpb3") == "zengm"
    year = datetime.now().year if fresh else save_year(config)
    uni = {"calendar": CalendarState(season=year).to_dict(), "teams": {}, "players": {}, "slots": {},
           "ledger": {}, "journal": {}, "deals": {}, "offers": {}, "declares": [], "recorded": {}, "last_day": {},
           "db": {"sims": {}}, "outbox": {}, "events": [], "news": [], "awards_seen": [], "sim_no_global": 0}
    for league in config.leagues:
        for row in rows[league.key]:
            uni["teams"][row["id"]] = team_record(row, league.key)
        path = fbpb3_save(config, league.key)
        if path.exists() and not fresh:
            read_league(uni, league.key, path, rows, year)
        else:
            uni["slots"][league.key] = {row["id"]: [] for row in rows[league.key]}
    if fresh:
        populate(uni, seed)
        seed_contracts(uni, seed)
    return uni


def load_seed(path):
    return json.loads(path.read_text(encoding="utf-8"))
