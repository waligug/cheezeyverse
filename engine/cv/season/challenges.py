import operator

from .points import is_double_double, is_triple_double
from .util import rng_for

OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}
TIERS = ("easy", "medium", "hard")
NO_REPEAT_SIMS = 10


def eligible(challenge, player):
    positions = challenge.get("positions")
    return not positions or player.get("pos") in positions


GAME_MINUTES = {"prep": 32, "college": 40, "pro": 48}
GAME_MAX = {"pts": 40, "reb": 20, "ast": 15, "stl": 6, "blk": 6, "tpm": 8, "tpa": 15, "ftm": 14, "fta": 18, "fgm": 16,
            "fga": 28, "oreb": 8, "dreb": 15, "wins": 1, "dd": 1, "td": 1}
STAND_IN = {"easy": 4, "medium": 8, "hard": 14}


def game_max(stat, player):
    if stat == "min":
        return GAME_MINUTES.get(player.get("level"), 48)
    return GAME_MAX.get(stat)


def short_of_games(challenge, games):
    """His team had fewer games than it needs: none at all, or fewer than a count of separate games."""
    if games is None:
        return False
    needed = (challenge.get("stat_check") or {}).get("games", 1)
    return games < 1 or (needed != "total" and needed > games)


def playable(challenge, player, games):
    """Can he finish it in `games` team games? A count of games needs that many, and a total or a one-game line
    needs a number one player can reach (a prep game is 32 minutes, one win a game). None means not known.
    Only for dealing: settlement pays any real win."""
    if games is None:
        return True
    if short_of_games(challenge, games):
        return False
    check = challenge.get("stat_check") or {}
    needed = check.get("games", 1)
    if check.get("op") not in (">=", ">") or "value" not in check:
        return True
    top = game_max(check.get("stat"), player)
    if top is None:
        return True
    return check["value"] <= top * (games if needed == "total" else 1)


def stand_in(tier, games):
    """A pool with nothing playable left for a tier: points across the sim, sized to the games he has."""
    n = STAND_IN[tier] * games
    return f"ch_total_{tier}_{n}", {"id": f"ch_total_{tier}_{n}", "tier": tier, "positions": None,
                                    "text": f"Score {n} points across the sim, any way you can.",
                                    "stat_check": {"stat": "pts", "op": ">=", "value": n, "games": "total",
                                                   "window": "sim"}}


def deal(pool, player, sim_id, history, games=None, seed="cv", basis="estimate"):
    """One offer per tier as {id: spec}, only ones he can finish in the games his team has next sim. No games, none."""
    if games is not None and games < 1:
        return {}
    recent = {cid for offered in history[-NO_REPEAT_SIMS:] for cid in offered}
    rng = rng_for(seed, "challenge", sim_id, player["id"])
    specs = {}
    for tier in TIERS:
        tier_pool = sorted((c for c in pool if c["tier"] == tier and eligible(c, player)),
                           key=lambda c: c["id"])
        if not tier_pool:
            raise ValueError(f"no {tier} challenge fits {player.get('pos')}")
        fits = [c for c in tier_pool if playable(c, player, games)]
        fresh = [c for c in fits if c["id"] not in recent]
        choices = fresh or fits
        if choices:
            spec = rng.choice(choices)
            cid = spec["id"]
        else:
            cid, spec = stand_in(tier, games)
        spec = dict(spec, stat_check=dict(spec.get("stat_check") or {}))
        if games is not None:
            spec["stat_check"].update(games_next=games, games_basis=basis)
        specs[cid] = spec
    return specs


def deal_offers(pool, player, sim_id, history, seed="cv", games=None):
    return list(deal(pool, player, sim_id, history, games, seed))


def stat_of(line, stat):
    """One stat off a box line, the same for dealing and settling. ZenGM lines carry reb and oreb, not dreb."""
    if stat == "dd":
        return 1 if is_double_double(line) else 0
    if stat == "td":
        return 1 if is_triple_double(line) else 0
    if stat == "wins":
        return 1 if line.get("win") else 0
    if stat == "dreb" and "dreb" not in line:
        return max(0, line.get("reb", 0) - line.get("oreb", 0))
    return line.get(stat, 0)


def on_floor(line):
    """The box's own flag wins, so a few seconds that round to 0 minutes is a game. A line with no minutes counts."""
    return bool(line["played"]) if "played" in line else line.get("min", 1) > 0


def played(lines):
    return [line for line in lines if on_floor(line)]


def evaluate(challenge, lines):
    """`games` is "total" (the sim's sum against value) or a number of separate games that must each pass.
    Only games he played count, and he must have played at least one, so a "<=" check cannot pass by sitting."""
    lines = played(lines)
    check = challenge["stat_check"]
    compare = OPS[check["op"]]
    target = check["value"]
    stat = check["stat"]
    needed = check.get("games", 1)
    if not lines:
        return {"passed": False, "progress": 0, "target": target if needed == "total" else needed}
    if needed == "total":
        total = sum(stat_of(line, stat) for line in lines)
        return {"passed": bool(compare(total, target)), "progress": total, "target": target}
    hits = sum(1 for line in lines if compare(stat_of(line, stat), target))
    return {"passed": hits >= needed, "progress": hits, "target": needed}
