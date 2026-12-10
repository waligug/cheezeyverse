"""AI players: one age curve sets what a typical player is worth at each age, so a fresh universe
already looks like one that has been running for years, and yearly growth keeps it that way."""
from .constants import POSITIONS, POTENTIAL_OF, RATINGS
from .names import hometown, make_name, pick_nation
from .util import clamp

CURVE = {
    "prep": {14: 33, 15: 36.5, 16: 40, 17: 43, 18: 44},
    "college": {17: 43, 18: 45, 19: 48, 20: 50.5, 21: 52.5, 22: 54, 23: 55},
    "pro": {20: 60, 21: 60.5, 22: 61, 23: 62.5, 24: 64, 25: 65, 26: 65.5, 27: 66, 28: 66, 29: 65.5, 30: 64,
            31: 63, 32: 61.5, 33: 60, 34: 58, 35: 56, 36: 53, 37: 50, 38: 47, 39: 44, 40: 41},
}
SPREAD = {"prep": 5.5, "college": 6.5, "pro": 7.0}
GROWTH = ((17, 3.5), (21, 2.5), (23, 1.0), (26, 0.5), (29, 0.0), (30, -0.8), (31, -1.3), (32, -1.8), (33, -2.3),
          (99, -2.8))
RATING_FLOOR, RATING_CEIL = 5, 99
POSITION_BIAS = {
    "PG": {"Handling": 12, "Passing": 12, "3pShot": 6, "JumpShot": 4, "FtShot": 4, "Quickness": 8, "Stealing": 5,
           "PerimeterDefense": 4, "Blocking": -14, "OReb": -10, "DReb": -8, "InsideScoring": -8, "PostDefense": -10,
           "Strength": -8},
    "SG": {"JumpShot": 9, "3pShot": 9, "FtShot": 6, "Handling": 5, "Quickness": 5, "PerimeterDefense": 3,
           "Blocking": -9, "OReb": -7, "DReb": -5, "PostDefense": -6, "Strength": -4},
    "SF": {"Quickness": 3, "PerimeterDefense": 5, "Stealing": 3, "Jumping": 4},
    "PF": {"InsideScoring": 7, "OReb": 8, "DReb": 8, "Strength": 8, "PostDefense": 7, "Blocking": 5, "3pShot": -7,
           "Handling": -8, "Passing": -4, "Quickness": -4},
    "C": {"Blocking": 13, "OReb": 12, "DReb": 12, "InsideScoring": 9, "PostDefense": 12, "Strength": 10,
          "Handling": -14, "3pShot": -16, "JumpShot": -6, "Passing": -6, "Quickness": -8, "PerimeterDefense": -6},
}
HEIGHT = {"PG": 74, "SG": 77, "SF": 79, "PF": 81, "C": 83}
WEIGHT = {"PG": 188, "SG": 204, "SF": 218, "PF": 234, "C": 250}
YOUTH = {14: (4, 40), 15: (3, 28), 16: (2, 18), 17: (1, 10), 18: (0.5, 5)}
NOISE = 6.0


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


def curve(level, age):
    table = CURVE[level]
    return table[int(clamp(age, min(table), max(table)))]


def growth_for(age):
    return next(g for edge, g in GROWTH if age <= edge)


def peak_ahead(level, age):
    """How much a typical player of this age still has to grow, all levels together."""
    total, a = 0.0, age
    while growth_for(a) > 0 and a < 29:
        total += growth_for(a)
        a += 1
    return total


def body(rng, pos, age):
    short, light = YOUTH.get(age, (0, 0))
    height = int(round(clamp(rng.gauss(HEIGHT[pos] - short, 1.6), 66, 89)))
    weight = int(round(clamp(rng.gauss(WEIGHT[pos] - light + (height - HEIGHT[pos]) * 5, 12), 130, 320)))
    return height, weight


def rate(rng, pos, target):
    raw = {name: target + POSITION_BIAS[pos].get(name, 0) + rng.gauss(0, NOISE) for name in RATINGS}
    raw["Stamina"] = target + 8 + rng.gauss(0, 5)
    shift = target - sum(raw.values()) / len(raw)
    return {name: int(round(clamp(v + shift, RATING_FLOOR, RATING_CEIL))) for name, v in raw.items()}


def tendencies(rng, pos, ratings):
    three = ratings["3pShot"] * 0.55 + {"PG": 8, "SG": 10, "SF": 4, "PF": -6, "C": -14}[pos] + rng.gauss(0, 5)
    return {"3pUsage": int(clamp(round(three), 2, 60)), "Fouling": int(clamp(round(rng.gauss(36, 6)), 15, 60))}


def new_player(rng, level, age, class_year, pos=None, quality=0.0, taken=None, season=None, nation=None):
    pos = pos or rng.choice(POSITIONS)
    dev = rng.gauss(0, 1)
    target = curve(level, age) + rng.gauss(0, SPREAD[level]) + quality
    ratings = rate(rng, pos, target)
    ahead = max(0.0, peak_ahead(level, age) * (1 + 0.3 * dev))
    potentials = {pot: int(clamp(round(ratings[name] + ahead + rng.gauss(0, 3)), ratings[name], RATING_CEIL))
                  for name, pot in POTENTIAL_OF.items()}
    nation = nation or pick_nation(rng, level)
    height, weight = body(rng, pos, age)
    p = {
        "id": f"p_{rng.getrandbits(32):08x}",
        "name": make_name(rng, nation, taken),
        "friend": False, "status": "active", "level": level, "team": None, "age": age,
        "class_year": class_year, "pos": pos, "ratings": ratings, "potentials": potentials,
        "tendencies": tendencies(rng, pos, ratings), "points": 0, "history": [],
        "nationality": nation, "hometown": hometown(rng, nation), "height": height, "weight": weight, "dev": round(dev, 2),
        "jersey": rng.choice((0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 20, 21, 22, 23, 24, 25, 30, 31, 32, 33, 34,
                              35, 40, 41, 42, 44, 45, 50, 55)),
    }
    if season is not None:
        p["dob"] = f"{rng.randint(1, 12)}/{rng.randint(1, 28)}/{season - age}"
    return p


def develop_ai(player, rng):
    """One offseason of growth along the age curve, faster or slower by the player's own development trait."""
    age = player["age"]
    step = growth_for(age)
    if step > 0 and age <= 22:
        step *= 1 + 0.35 * player.get("dev", 0.0)
    for name in player["ratings"]:
        delta = step + rng.gauss(0, 1.2)
        whole = int(delta // 1) + (1 if rng.random() < delta % 1 else 0)
        player["ratings"][name] = int(clamp(player["ratings"][name] + whole, RATING_FLOOR, 110))
