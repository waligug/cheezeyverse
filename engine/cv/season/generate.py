from .constants import POSITIONS, POTENTIAL_OF, RATINGS
from .util import clamp

FIRST = ("Jaylen", "Marcus", "Devon", "Eli", "Tyree", "Colt", "Mateo", "Noah", "Reggie", "Omar",
         "Dante", "Kai", "Silas", "Bryce", "Andre", "Leo", "Theo", "Zane", "Cam", "Isaiah")
LAST = ("Brooks", "Alvarez", "Whitfield", "Okafor", "Nguyen", "Pruitt", "Delgado", "Hayes", "Kowalski",
        "Mbeki", "Tran", "Ferris", "Rowe", "Santos", "Ward", "Lindqvist", "Booker", "Greer", "Mills", "Cole")
BASE = {"prep": 44, "college": 56, "pro": 60}
POSITION_BIAS = {
    "PG": {"Handling": 8, "Passing": 8, "3pShot": 4, "Blocking": -8, "OReb": -6, "InsideScoring": -6},
    "SG": {"JumpShot": 7, "3pShot": 7, "Handling": 3, "Blocking": -6, "OReb": -5},
    "SF": {"Quickness": 3, "PerimeterDefense": 4, "Stealing": 3},
    "PF": {"InsideScoring": 5, "OReb": 5, "DReb": 5, "Strength": 5, "3pShot": -5, "Handling": -5},
    "C": {"Blocking": 9, "OReb": 8, "DReb": 8, "InsideScoring": 6, "PostDefense": 8, "Handling": -9, "3pShot": -9},
}


def overall(player):
    values = list(player["ratings"].values())
    return round(sum(values) / len(values), 1) if values else 0.0


def potential_overall(player):
    values = list(player.get("potentials", {}).values())
    return round(sum(values) / len(values), 1) if values else overall(player)


def board_score(player, rng=None, noise=3.0, need_bonus=0.0):
    ovr = overall(player)
    upside = max(0.0, potential_overall(player) - ovr)
    youth = max(0, 23 - player.get("age", 21)) * 0.3
    jitter = rng.gauss(0, noise) if rng else 0.0
    return round(ovr + upside * 0.5 + youth + need_bonus + jitter, 3)


def new_player(rng, level, age, class_year, pos=None, quality=0.0):
    pos = pos or rng.choice(POSITIONS)
    ratings = {}
    for name in RATINGS:
        base = BASE[level] + quality + POSITION_BIAS[pos].get(name, 0)
        ratings[name] = int(clamp(rng.gauss(base, 7), 15, 95))
    potentials = {}
    for name, pot in POTENTIAL_OF.items():
        room = rng.randint(0, 14) if age < 22 else rng.randint(0, 4)
        potentials[pot] = ratings[name] + room
    return {
        "id": f"p_{rng.getrandbits(32):08x}",
        "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
        "friend": False, "status": "active", "level": level, "team": None, "age": age,
        "class_year": class_year, "pos": pos, "ratings": ratings, "potentials": potentials,
        "tendencies": {"3pUsage": 30 + (15 if pos in ("PG", "SG") else 0), "Fouling": 40},
        "points": 0, "history": [],
    }
