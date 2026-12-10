"""Realistic names, nationalities and hometowns for generated players (pools in game/names.json)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

GAME = Path(__file__).resolve().parents[3] / "game"
NAMES_FILE = GAME / "names.json"
LEVEL_INDEX = {"prep": 0, "college": 1, "pro": 2}
FIRST_NAME_CAP = 3


@lru_cache(maxsize=1)
def pools():
    data = json.loads(NAMES_FILE.read_text(encoding="utf-8"))
    return data["nations"], frozenset(data.get("avoid", []))


def pick_nation(rng, level):
    nations, _ = pools()
    codes = sorted(nations)
    return rng.choices(codes, [nations[c]["weight"][LEVEL_INDEX[level]] for c in codes])[0]


def taken_names(uni):
    """Full names and first-name counts already used by players still around, so new ones stay unique."""
    full, firsts = set(), {}
    for p in (uni or {}).get("players", {}).values():
        if p.get("status") in ("retired", "ended"):
            continue
        full.add(p["name"])
        first = p["name"].split(" ")[0]
        firsts[first] = firsts.get(first, 0) + 1
    return {"full": full, "firsts": firsts}


def make_name(rng, nation, taken=None):
    nations, avoid = pools()
    pool = nations[nation]
    taken = taken if taken is not None else {"full": set(), "firsts": {}}
    name = ""
    for attempt in range(60):
        first, last = rng.choice(pool["first"]), rng.choice(pool["last"])
        name = f"{first} {last}"
        if name in taken["full"] or name in avoid or (attempt < 40 and taken["firsts"].get(first, 0) >= FIRST_NAME_CAP):
            continue
        break
    else:
        name = f"{name} {rng.choice(('Jr.', 'II', 'III'))}"
    taken["full"].add(name)
    first = name.split(" ")[0]
    taken["firsts"][first] = taken["firsts"].get(first, 0) + 1
    return name


@lru_cache(maxsize=1)
def country_names():
    path = GAME / "countries.json"
    return {c["code"]: c["name"] for c in json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {}


def hometown(rng, nation):
    nations, _ = pools()
    city = rng.choice(nations[nation]["cities"])
    return city if nation == "US" else f"{city}, {country_names().get(nation, nation)}"
