import operator

from .points import COUNTING, is_double_double, is_triple_double
from .util import rng_for

OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}
TIERS = ("easy", "medium", "hard")
NO_REPEAT_SIMS = 10


def eligible(challenge, player):
    positions = challenge.get("positions")
    return not positions or player.get("pos") in positions


def deal_offers(pool, player, sim_id, history, seed="cv"):
    recent = {cid for offered in history[-NO_REPEAT_SIMS:] for cid in offered}
    rng = rng_for(seed, "challenge", sim_id, player["id"])
    offers = []
    for tier in TIERS:
        tier_pool = sorted((c for c in pool if c["tier"] == tier and eligible(c, player)),
                           key=lambda c: c["id"])
        fresh = [c for c in tier_pool if c["id"] not in recent]
        choices = fresh or tier_pool
        if not choices:
            raise ValueError(f"no {tier} challenge fits {player.get('pos')}")
        offers.append(rng.choice(choices)["id"])
    return offers


def _value(stat, line):
    if stat == "dd":
        return 1 if is_double_double(line) else 0
    if stat == "td":
        return 1 if is_triple_double(line) else 0
    if stat == "wins":
        return 1 if line.get("win") else 0
    if stat in COUNTING or stat in line:
        return line.get(stat, 0)
    return 0


def evaluate(challenge, lines):
    check = challenge["stat_check"]
    compare = OPS[check["op"]]
    target = check["value"]
    needed = check.get("games", 1)
    stat = check["stat"]
    if not lines:
        return {"passed": False, "progress": 0, "target": target}
    if check.get("window", "sim") == "game":
        hits = sum(1 for line in lines if compare(_value(stat, line), target))
        return {"passed": hits >= needed, "progress": hits, "target": needed}
    total = sum(_value(stat, line) for line in lines)
    enough_games = len(lines) >= needed
    return {"passed": enough_games and compare(total, target), "progress": total, "target": target}
