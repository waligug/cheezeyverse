"""Weekly challenges built for one player: targets come from his own recent games, so each tier
has about the same odds for everybody (easy usually yours, hard needs a big night)."""
from . import challenges
from .traits import played
from .util import rng_for

TARGET_ODDS = {"easy": 0.85, "medium": 0.55, "hard": 0.25}
TIER_ODDS = {"easy": 0.93, "medium": 0.64, "hard": 0.32}
TIER_BANDS = {"easy": (0.82, 0.995), "medium": (0.5, 0.78), "hard": (0.18, 0.48)}
HISTORY_GAMES = 15
MIN_HISTORY = 4
UPSIDE_WEIGHT = 0.1
UPSIDE_SCALE = 1.6
SKILL_RATINGS = {
    "pts": ("InsideScoring", "JumpShot", "3pShot"), "fgm": ("InsideScoring", "JumpShot"),
    "reb": ("DReb", "OReb", "Jumping"), "oreb": ("OReb", "Jumping"), "dreb": ("DReb", "Strength"),
    "ast": ("Passing", "Handling"), "stl": ("Stealing", "PerimeterDefense"), "blk": ("Blocking", "Jumping"),
    "tpm": ("3pShot",), "ftm": ("FtShot", "InsideScoring"), "fta": ("InsideScoring", "Strength"),
    "min": ("Stamina",), "tov": ("Handling",), "dd": ("DReb", "InsideScoring"),
}
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen twenty".split()


def word(n):
    return WORDS[n] if 0 <= n < len(WORDS) else str(n)


def stat_of(line, stat):
    if stat == "min":
        return int(line.get("min", 0))
    return challenges.stat_of(line, stat)


def remember_games(player, lines):
    log = player.setdefault("game_log", [])
    log.extend({k: v for k, v in line.items() if isinstance(v, (int, float))} for line in lines)
    del log[:-HISTORY_GAMES]
    counts = player.setdefault("games_per_sim", [])
    counts.append(len(lines))
    del counts[:-4]


def games_next(player, default=2):
    counts = [c for c in player.get("games_per_sim", [])[-2:] if c]
    return min(counts) if counts else default


def _dist(values):
    out = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    total = sum(out.values())
    return {k: c / total for k, c in out.items()}


def game_dist(lines, stat, played_only=False):
    """Chance of each value in one team game. A DNP is a game with nothing in it."""
    base = [(stat_of(l, stat) if played(l) else None) for l in lines]
    real = _dist([v for v in base])
    upside = _dist([(round(v * UPSIDE_SCALE) if v is not None else None) for v in base])
    keys = set(real) | set(upside)
    return {k: (1 - UPSIDE_WEIGHT) * real.get(k, 0) + UPSIDE_WEIGHT * upside.get(k, 0) for k in keys}


def hit_chance(dist, op, n):
    if op == ">=":
        return sum(p for v, p in dist.items() if v is not None and v >= n)
    return sum(p for v, p in dist.items() if v is not None and v <= n)


def binom_at_least(q, games, need):
    from math import comb
    return sum(comb(games, k) * q ** k * (1 - q) ** (games - k) for k in range(need, games + 1))


def total_tail(dist, games):
    """tail[n] = chance his total over `games` team games is at least n."""
    per = {}
    for v, p in dist.items():
        key = 0 if v is None else int(v)
        per[key] = per.get(key, 0) + p
    acc = [1.0]
    for _ in range(games):
        nxt = [0.0] * (len(acc) + max(per))
        for a, pa in enumerate(acc):
            if pa:
                for v, pv in per.items():
                    nxt[a + v] += pa * pv
        acc = nxt
    tail, run = [0.0] * (len(acc) + 1), 0.0
    for n in range(len(acc) - 1, -1, -1):
        run += acc[n]
        tail[n] = run
    return tail


def chance(tpl, n, g, dist, games, tail=None):
    if tpl["mode"] == "total":
        tail = tail if tail is not None else total_tail(dist, games)
        return tail[n] if n < len(tail) else 0.0
    q = hit_chance(dist, tpl["op"], n)
    if tpl["mode"] == "game":
        return 1 - (1 - q) ** games
    return binom_at_least(q, games, g)


def targets(tpl, dist, games):
    if tpl["mode"] == "games" and games < 2:
        return []
    top = max([v for v in dist if v is not None] or [0])
    tail = total_tail(dist, games) if tpl["mode"] == "total" else None
    if tpl.get("n") is not None:
        ns = [tpl["n"]]
    elif tpl["mode"] == "total":
        ns = range(1, len(tail))
    elif tpl["op"] == "<=":
        ns = range(0, top + 1)
    else:
        ns = range(1, top + 2)
    gs = range(2, games + 1) if tpl["mode"] == "games" else [1]
    return [(n, g, chance(tpl, n, g, dist, games, tail)) for n in ns for g in gs]


def eligible(tpl, player):
    return not tpl.get("positions") or player.get("pos") in tpl["positions"]


def skill_weight(player, stat):
    ratings = player.get("ratings", {})
    vals = [ratings.get(r, 45) for r in SKILL_RATINGS.get(stat, ())] or [45]
    return 1.0 + max(0.0, (sum(vals) / len(vals) - 40) / 20)


def fill_text(tpl, n, g):
    text = tpl["text"].replace(" or fewer", "") if tpl["op"] == "<=" and n == 0 else tpl["text"]
    text = text.replace("{n}", word(n)).replace("{g}", word(g))
    return text.replace("{s}", "" if n == 1 else "s")


def lines_for(player, prior):
    log = list(player.get("game_log", []))
    if len(log) < MIN_HISTORY and prior:
        log = log + list(prior)[:MIN_HISTORY * 3]
    return log


def offer_id(tpl, n, g):
    return f"{tpl['id']}:{n}:{g}"


def deal(templates, player, sim_id, history, prior=None, seed="cv", games=None, basis="estimate"):
    """Three offers (easy, medium, hard), each a different stat, as {id: spec}. `games` is what the caller knows of
    his team's games next sim (fixtures, a playoff minimum); without it the recent sims stand in."""
    own_log = list(player.get("game_log", []))
    avg_peers = len(own_log) < MIN_HISTORY and bool(prior)
    avg_games = sum(1 for l in own_log if played(l))
    lines = lines_for(player, prior)
    if not lines:
        return {}
    games = games if games is not None else games_next(player)
    rng = rng_for(seed, "quest", sim_id, player["id"])
    recent = {cid.split(":")[0] for offered in history[-3:] for cid in offered}
    used, specs = set(), {}
    dists = {}
    for tier in ("easy", "medium", "hard"):
        low, high = TIER_BANDS[tier]
        options = []
        for tpl in sorted(templates, key=lambda t: t["id"]):
            if tpl["stat"] in used or not eligible(tpl, player):
                continue
            dist = dists.setdefault(tpl["stat"], game_dist(lines, tpl["stat"]))
            fits = [(abs(p - TIER_ODDS[tier]), n, g, p) for n, g, p in targets(tpl, dist, games)
                    if low <= p <= high and reachable(tpl, n, g, player, games)]
            if not fits:
                continue
            gap, n, g, p = min(fits)
            weight = skill_weight(player, tpl["stat"]) * (0.3 if tpl["id"] in recent else 1.0)
            options.append((weight, tpl, n, g, p))
        if not options:
            options = _closest(templates, player, lines, games, used, dists, TIER_ODDS[tier])
        if not options:
            continue
        pick = _weighted(rng, options)
        weight, tpl, n, g, p = pick
        used.add(tpl["stat"])
        avg = _avg(lines, tpl["stat"])
        specs[offer_id(tpl, n, g)] = {
            "tier": tier, "text": fill_text(tpl, n, g),
            "stat_check": {"stat": tpl["stat"], "op": tpl["op"], "value": n,
                           "games": games_of(tpl, g), "window": "sim", "avg": avg,
                           "avg_games": avg_games, "avg_peers": avg_peers,
                           "games_next": games, "games_basis": basis,
                           "odds": round(p, 2)}}
    order = {"easy": 0, "medium": 1, "hard": 2}
    return dict(sorted(specs.items(), key=lambda kv: order[kv[1]["tier"]]))


def games_of(tpl, g):
    return "total" if tpl["mode"] == "total" else (g if tpl["mode"] == "games" else 1)


def reachable(tpl, n, g, player, games):
    """The fallback pool's rule, so neither generator deals a line one player cannot put up."""
    check = {"stat": tpl["stat"], "op": tpl["op"], "value": n, "games": games_of(tpl, g)}
    return challenges.playable({"stat_check": check}, player, games)


def _closest(templates, player, lines, games, used, dists, want):
    """When nothing lands in the tier's band (a player who rarely plays), take the likeliest left."""
    best = []
    for tpl in sorted(templates, key=lambda t: t["id"]):
        if tpl["stat"] in used or not eligible(tpl, player):
            continue
        dist = dists.setdefault(tpl["stat"], game_dist(lines, tpl["stat"]))
        for n, g, p in targets(tpl, dist, games):
            if p >= 0.05 and reachable(tpl, n, g, player, games):
                best.append((abs(p - want), tpl, n, g, p))
    best.sort(key=lambda o: (o[0], o[1]["id"]))
    return [(1.0, tpl, n, g, p) for _, tpl, n, g, p in best[:3]]


def _weighted(rng, options):
    total = sum(o[0] for o in options)
    roll = rng.random() * total
    for o in options:
        roll -= o[0]
        if roll <= 0:
            return o
    return options[-1]


def _avg(lines, stat):
    games = [l for l in lines if played(l)]
    return round(sum(stat_of(l, stat) for l in games) / len(games), 1) if games else 0.0
