"""One league's season on disk (world.json): schedule, results, box scores, season totals, playoffs."""
from __future__ import annotations

import json
import os
from pathlib import Path

WORLD_FILE = "world.json"
FIRST_DAY = 1

RULES = {
    "prep": {"zengm": {"quarterLength": 8, "pace": 88}, "round_robins": 2, "preseason_games": 4,
             "playoff_teams": 8, "series": [3, 3, 3], "series_gap": 2},
    "college": {"zengm": {"numPeriods": 2, "quarterLength": 20, "pace": 84}, "round_robins": 2, "preseason_games": 4,
                "playoff_teams": 8, "series": [1, 1, 1], "series_gap": 3},
    "pro": {"zengm": {"quarterLength": 12}, "round_robins": 3, "preseason_games": 4,
            "playoff_teams": 8, "series": [7, 7, 7], "series_gap": 1},
}

TOTALS = ("gp", "gs", "min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "oreb", "reb", "ast", "stl", "blk",
          "tov", "pf", "pm")


def add_career(career, stats, players):
    """Sum one season's regular-season totals into a career book keyed by universe id (seats get reused)."""
    out = {uid: dict(t) for uid, t in (career or {}).items()}
    for sid, t in stats.items():
        uid = str(players.get(sid, {}).get("uni", f"sid:{sid}"))
        row = out.setdefault(uid, {k: 0 for k in TOTALS})
        for k in TOTALS:
            row[k] = row.get(k, 0) + t.get(k, 0)
    return out


def rules_for(key):
    rules = json.loads(json.dumps(RULES.get(key, RULES["pro"])))
    override = os.environ.get(f"CV_ZENGM_RULES_{key.upper()}")
    if override:
        rules.update(json.loads(override))
    return rules


def path_in(save_dir):
    return Path(save_dir) / WORLD_FILE


def load(save_dir):
    path = path_in(save_dir)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save(save_dir, world):
    path = path_in(save_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(world, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)
    return path


def round_robin(teams):
    """Circle method: rounds of (home, away) pairs, every team once per round (a bye when odd)."""
    order = list(teams) + ([None] if len(teams) % 2 else [])
    n, rounds = len(order), []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = order[i], order[n - 1 - i]
            if a is not None and b is not None:
                pairs.append((a, b) if (r + i) % 2 else (b, a))
        rounds.append(pairs)
        order = [order[0], order[-1], *order[1:-1]]
    return rounds


def new_season(key, season, teams, lengths):
    """teams: [{"id", "name"}] in team-number order. lengths: {"preseason", "regular"} in days."""
    rules = rules_for(key)
    ids = [t["id"] for t in teams]
    schedule, gid = [], 0
    pre = round_robin(ids)[:rules["preseason_games"]]
    for n, pairs in enumerate(pre):
        day = FIRST_DAY + n * max(1, lengths["preseason"] // max(1, len(pre)))
        for home, away in pairs:
            gid += 1
            schedule.append({"gid": gid, "day": day, "home": home, "away": away, "phase": "preseason"})
    rounds = []
    for k in range(rules["round_robins"]):
        rounds += [[(b, a) if k % 2 else (a, b) for a, b in pairs] for pairs in round_robin(ids)]
    first_regular = FIRST_DAY + lengths["preseason"]
    span = lengths["regular"]
    for n, pairs in enumerate(rounds):
        day = first_regular + (n * span) // len(rounds)
        for home, away in pairs:
            gid += 1
            schedule.append({"gid": gid, "day": day, "home": home, "away": away, "phase": "regular"})
    return {"league": key, "season": season, "day": 0, "rules": rules, "teams": teams, "schedule": schedule,
            "next_gid": gid + 1, "first_regular": first_regular, "first_playoff": first_regular + span,
            "results": {}, "boxes": {}, "stats": {}, "players": {}, "playoffs": None, "champions": [],
            "weekly": [], "season_awards": [], "transactions": [], "history": []}


def team_ids(world):
    return [t["id"] for t in world["teams"]]


def record(world, phase="regular"):
    rows = {tid: {"w": 0, "l": 0, "pf": 0, "pa": 0, "hw": 0, "hl": 0, "dw": 0, "dl": 0, "seq": []} for tid in team_ids(world)}
    division = {t["id"]: t.get("division", 0) for t in world["teams"]}
    for g in world["schedule"]:
        res = world["results"].get(str(g["gid"]))
        if not res or g["phase"] != phase:
            continue
        for me, opp, mine, theirs in ((g["home"], g["away"], res["home"], res["away"]),
                                      (g["away"], g["home"], res["away"], res["home"])):
            row, won = rows[me], mine > theirs
            row["w" if won else "l"] += 1
            row["pf"] += mine
            row["pa"] += theirs
            if me == g["home"]:
                row["hw" if won else "hl"] += 1
            if division[me] and division[me] == division[opp]:
                row["dw" if won else "dl"] += 1
            row["seq"].append(won)
    return rows


def ranked(world, rows=None):
    rows = rows or record(world)
    order = team_ids(world)
    return sorted(order, key=lambda t: (-(rows[t]["w"] / max(1, rows[t]["w"] + rows[t]["l"])),
                                        -(rows[t]["pf"] - rows[t]["pa"]), order.index(t)))


def unplayed(world, phase):
    return [g for g in world["schedule"] if g["phase"] == phase and str(g["gid"]) not in world["results"]]


def clock(save_dir):
    """What leagueclock reads from a save: the day it sits on and where its schedule ends."""
    world = load(save_dir)
    if not world:
        return {}
    regular = [g["day"] for g in world["schedule"] if g["phase"] == "regular"]
    out = {"day": world["day"]} if world["day"] else {}
    if regular:
        out.update(first_regular=world["first_regular"], last_regular=max(regular), first_playoff=world["first_playoff"])
    return out
