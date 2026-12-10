"""Fill every team of a brand new universe with AI players that look like a league already in its tenth year."""
from __future__ import annotations

from .generate import new_player
from .names import taken_names
from .seats import league_teams, season_of
from .util import rng_for

ROSTER = 12
SPOTS = ("PG", "PG", "SG", "SG", "SF", "SF", "SF", "PF", "PF", "PF", "C", "C")
PRO_AGES = dict(zip(range(22, 36), (10, 13, 17, 18, 18, 20, 20, 19, 18, 17, 17, 14, 12, 11)))
FIRST_AGE = {"prep": 13, "college": 17}


def roster_ages(rng, level):
    if level == "pro":
        ages = rng.choices(list(PRO_AGES), list(PRO_AGES.values()), k=ROSTER)
        return [(a, a - 21) for a in ages]
    return [(FIRST_AGE[level] + year, year) for year in (1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4)]


def populate(uni, seed="cv", roster=ROSTER):
    season, taken, made = season_of(uni), taken_names(uni), 0
    for level in ("prep", "college", "pro"):
        for tid in league_teams(uni, level):
            if any(p.get("team") == tid and p["status"] == "active" and not p.get("friend") for p in uni["players"].values()):
                continue
            rng = rng_for(seed, "populate", season, tid)
            spots = list(SPOTS[:roster])
            rng.shuffle(spots)
            numbers = set()
            for (age, year), pos in zip(roster_ages(rng, level), spots):
                p = new_player(rng, level, age, year, pos=pos, taken=taken, season=season)
                while p["jersey"] in numbers:
                    p["jersey"] = rng.randint(0, 55)
                numbers.add(p["jersey"])
                p["team"] = tid
                uni["players"][p["id"]] = p
                made += 1
    return made
