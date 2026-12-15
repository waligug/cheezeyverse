"""Loud checks that a universe still looks like basketball: rating bands per league and stat lines per season.
Each returns a list of plain problems; empty means fine."""
from __future__ import annotations

import statistics as st
from collections import Counter

from .generate import overall

RATING_BANDS = {"prep": (32, 46), "college": (42, 56), "pro": (55, 69)}
SPREAD_BAND = (2.5, 10.0)
JUNK_OVR = 15
ROSTER_BAND = (8, 15)
STAT_BANDS = {
    "prep": {"team_ppg": (40, 80), "top_ppg": (14, 36), "top_rpg": (7, 18), "top_apg": (3, 11)},
    "college": {"team_ppg": (58, 90), "top_ppg": (16, 34), "top_rpg": (8, 16), "top_apg": (4, 10)},
    "pro": {"team_ppg": (95, 125), "top_ppg": (22, 38), "top_rpg": (10, 17), "top_apg": (7, 13)},
}
MAX_GAME = {"pts": 75, "reb": 35, "ast": 25}
FG_BAND = (0.38, 0.52)


def rating_audit(uni):
    problems, by_level, teams = [], {}, Counter()
    for p in uni["players"].values():
        if p["status"] != "active" or not p.get("team") or p.get("friend"):
            continue
        ovr = overall(p)
        by_level.setdefault(p["level"], []).append(ovr)
        teams[p["team"]] += 1
        if ovr < JUNK_OVR:
            problems.append(f"{p['name']} ({p['level']}) is a {ovr} overall, which is junk")
    means = {}
    for level, (lo, hi) in RATING_BANDS.items():
        xs = by_level.get(level, [])
        if len(xs) < 10:
            problems.append(f"{level} has only {len(xs)} AI players")
            continue
        means[level], sd = st.mean(xs), st.pstdev(xs)
        if not lo <= means[level] <= hi:
            problems.append(f"{level} average overall {means[level]:.1f} is outside {lo} to {hi}")
        if not SPREAD_BAND[0] <= sd <= SPREAD_BAND[1]:
            problems.append(f"{level} overall spread {sd:.1f} is outside {SPREAD_BAND[0]} to {SPREAD_BAND[1]}")
    if len(means) == 3 and not means["prep"] < means["college"] < means["pro"]:
        problems.append("leagues are out of order: prep, college and pro should each be better than the last")
    for tid, team in uni["teams"].items():
        if not ROSTER_BAND[0] <= teams[tid] <= ROSTER_BAND[1]:
            problems.append(f"{tid} has {teams[tid]} AI players")
    names = Counter(p["name"] for p in uni["players"].values() if p["status"] == "active")
    problems += [f"two active players are both named {n}" for n, c in names.items() if c > 1]
    return problems


def stat_audit(world, min_games=10):
    """One league's season so far (world.json). Skips lines until teams have played min_games regular-season games."""
    key, problems = world["league"], []
    bands = STAT_BANDS.get(key)
    phase = {str(g["gid"]): g["phase"] for g in world.get("schedule", [])}
    games = [r for gid, r in world["results"].items() if phase.get(gid, "regular") == "regular"]
    if not bands or len(games) < min_games * len(world["teams"]) // 2:
        return problems
    pts = [r["home"] + r["away"] for r in games]
    team_ppg = st.mean(pts) / 2
    lo, hi = bands["team_ppg"]
    if not lo <= team_ppg <= hi:
        problems.append(f"{key} teams average {team_ppg:.1f} points, outside {lo} to {hi}")
    stats = [s for s in world["stats"].values() if s["gp"] >= min_games]
    for stat, band in (("pts", "top_ppg"), ("reb", "top_rpg"), ("ast", "top_apg")) if stats else ():
        top = max(s[stat] / s["gp"] for s in stats)
        lo, hi = bands[band]
        if not lo <= top <= hi:
            problems.append(f"{key} {stat} leader averages {top:.1f}, outside {lo} to {hi}")
    fgm, fga = sum(s["fgm"] for s in stats), sum(s["fga"] for s in stats)
    if fga and not FG_BAND[0] <= fgm / fga <= FG_BAND[1]:
        problems.append(f"{key} shoots {fgm / fga:.3f} from the field, outside {FG_BAND[0]} to {FG_BAND[1]}")
    for gid, box in world["boxes"].items():
        for side in box["teams"]:
            for p in side["players"]:
                for stat, cap in MAX_GAME.items():
                    if p["line"].get(stat, 0) > cap:
                        problems.append(f"{p['name']} had {p['line'][stat]} {stat} in game {gid}")
    return problems
