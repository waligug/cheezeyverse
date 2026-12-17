"""Traits: earned from what a friend really did on the floor. The ones he wears change how he plays in the sim.

The stored truth is a book of whole counts per level, regular season and playoff games apart (trait_book). Progress
is derived from it: each level's count / UNITS[level][stat], summed, in seasons. Only the display is rounded."""
import logging
from fractions import Fraction
from math import ceil

from . import pacing
from .util import ensure

LOG = logging.getLogger(__name__)

BOOK_VERSION = 3
KEEP_IDS = 64
TIERS = ("Bronze", "Silver", "Gold")
STEPS = (2, 6, 22)
SLOTS = {"prep": 2, "college": 3, "pro": 4}
SCALE = {"prep": 1.0, "college": 1.0, "pro": 1.0}
# One season's worth of each stat at each level, from the live leagues (Dec 2026, rotation players: 12+ minutes,
# half the games, on pace for a full season). Unit = sqrt(p75 * p90), capped at p95 * 18 / Gold so the best in any
# stat can reach Gold in a long career. Double-doubles use 0.6 * p90 with a floor of 2: they are rare in prep.
UNITS = {
    "prep": {"min": 680, "pts": 310, "tpm": 34, "reb": 180, "oreb": 50, "ast": 115, "stl": 28, "blk": 12, "fta": 65,
             "dd": 2, "stops": 11, "money": 14},
    "college": {"min": 800, "pts": 360, "tpm": 50, "reb": 180, "oreb": 45, "ast": 105, "stl": 33, "blk": 23, "fta": 90,
                "dd": 2, "stops": 16, "money": 11},
    "pro": {"min": 1730, "pts": 1020, "tpm": 180, "reb": 420, "oreb": 120, "ast": 260, "stl": 65, "blk": 75, "fta": 210,
            "dd": 16, "stops": 36, "money": 27},
}
RAW = ("gp", "gs", "min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "oreb", "reb", "ast", "stl", "blk", "tov", "pf")
EVENTS = {
    "dd": lambda l: sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if l.get(k, 0) >= 10) >= 2,
    "stops": lambda l: l.get("stl", 0) + l.get("blk", 0) >= 2,
    "money": lambda l: l.get("fga", 0) >= 6 and l.get("fgm", 0) * 2 >= l.get("fga", 0),
}
KEYS = RAW + tuple(EVENTS)

CATALOG = {
    "sniper": {"name": "Sniper", "stat": "tpm", "what": "threes made", "noun": ("three", "threes"),
               "mods": {"acc3": 0.007}, "tend": {"three": 0.03}, "does": "Makes threes more often and takes more of them."},
    "bucket": {"name": "Bucket Getter", "stat": "pts", "what": "points scored", "noun": ("point", "points"),
               "mods": {"accMid": 0.006}, "tend": {"shoot": 0.025}, "does": "Looks for his shot more and hits more jumpers."},
    "glass": {"name": "Glass Cleaner", "stat": "reb", "what": "rebounds", "noun": ("rebound", "rebounds"),
              "mods": {"reb": 0.022}, "does": "Wins more rebounds."},
    "putback": {"name": "Putback Artist", "stat": "oreb", "what": "offensive rebounds", "noun": ("offensive board", "offensive boards"),
                "mods": {"accRim": 0.012, "reb": 0.012},
                "does": "Crashes the glass harder and finishes more shots at the rim."},
    "general": {"name": "Floor General", "stat": "ast", "what": "assists", "noun": ("assist", "assists"),
                "mods": {"pass": 0.018}, "does": "Passes better, so more of his passes turn into buckets."},
    "pickpocket": {"name": "Pickpocket", "stat": "stl", "what": "steals", "noun": ("steal", "steals"),
                   "mods": {"steal": 0.02}, "does": "Gets more steals."},
    "swatter": {"name": "Swatter", "stat": "blk", "what": "blocks", "noun": ("block", "blocks"),
                "mods": {"block": 0.01}, "does": "Blocks more shots."},
    "magnet": {"name": "Foul Magnet", "stat": "fta", "what": "free throws taken", "noun": ("free throw", "free throws"),
               "tend": {"draw": 0.07}, "does": "Draws more fouls when he shoots."},
    "ironman": {"name": "Iron Man", "stat": "min", "what": "minutes played", "noun": ("minute", "minutes"),
                "injury": 0.1, "does": "Misses fewer games when he gets hurt."},
    "double": {"name": "Double Trouble", "stat": "dd", "what": "double-doubles", "noun": ("double-double", "double-doubles"),
               "mods": {"accPost": 0.01, "reb": 0.006}, "does": "Scores better in the post and rebounds a bit more."},
    "stopper": {"name": "Stopper", "stat": "stops", "what": "games with 2 or more steals and blocks", "noun": ("stop game", "stop games"),
                "mods": {"defense": 0.015, "steal": 0.015, "block": 0.008},
                "does": "Defends better all over the floor and gets his hands on more balls."},
    "money": {"name": "Money", "stat": "money", "what": "games making half his shots or better on 6 or more tries",
              "noun": ("money game", "money games"), "mods": {"accMid": 0.007, "accRim": 0.007, "acc3": 0.007},
              "does": "Makes a little more of every kind of shot."},
}


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def played(line):
    """He got on the floor. A few seconds round to 0 minutes, so the box's own flag wins when it has one."""
    if not isinstance(line, dict):
        return False
    return bool(line["played"]) if "played" in line else _num(line.get("min")) > 0


def add_line(cell, line):
    clean = {k: _num(line.get(k)) for k in RAW}
    cell["gp"] = cell.get("gp", 0) + 1
    for k in RAW[1:]:
        cell[k] = cell.get(k, 0) + int(round(clean[k]))
    for k, test in EVENTS.items():
        cell[k] = cell.get(k, 0) + (1 if test(clean) else 0)


def unit(level, stat):
    return UNITS.get(level, UNITS["prep"]).get(stat) or 1


def _held(player, tid):
    return int(_num((((player.get("traits") or {}).get(tid)) or {}).get("tier", 0)))


def _whole(d):
    return {k: int(round(_num(d.get(k)))) for k in KEYS if _num(d.get(k)) > 0} if isinstance(d, dict) else {}


def _cell(book, level):
    cell = book["lv"].get(level)
    if not isinstance(cell, dict):
        cell = book["lv"][level] = {}
    for b in ("reg", "post"):
        cell[b] = _whole(cell.get(b))
    cell["ev_gp"] = int(_num(cell.get("ev_gp")))
    return cell


def _note(book, key, value):
    ensure(book, "est", {})[key] = value


def _num_key(d, k):
    return isinstance(d, dict) and k in d and isinstance(d[k], (int, float)) and not isinstance(d[k], bool)


def _complete(totals):
    return bool(totals) and all(_num_key(totals, k) for k in KEYS) and isinstance(totals.get("post"), dict)


def _levels(player, level, totals):
    """Where history the world cannot place was earned: the levels he moved up from, and this one too unless the
    world shows he has played only this season here (then it knows all of this level)."""
    prior = {h.get("from") for h in player.get("history") or [] if isinstance(h, dict) and h.get("event") == "moved"
             and h.get("from") in UNITS and h.get("from") != level}
    here_known = _complete(totals) and _num(totals.get("ev_gp")) >= _num(totals.get("gp"))
    return [lv for lv in UNITS if lv in prior] + ([] if prior and here_known else [level])


def _migrate(book, player, old, level, totals, this):
    """A tally from before the book: one count for every level and phase. What the world can place (his regular
    season career here, this season's playoffs and events) goes in its cell; a zero it sends is a real zero. The
    rest is history nobody can date. It sits in its own bucket, is priced at the kindest level he could have earned
    it, and is never added to. Keys the world did not send stay open until its first report that has them."""
    book["old"] = old
    cell, known = _cell(book, level), {}
    for k in KEYS:
        if _num_key(totals, k):
            cell["reg"][k] = known[k] = max(0, int(round(totals[k])) - this["reg"].get(k, 0))
    post = (totals or {}).get("post")
    if isinstance(post, dict):
        for k in KEYS:
            cell["post"][k] = max(0, int(round(_num(post.get(k)))) - this["post"].get(k, 0))
            known[k] = known.get(k, 0) + cell["post"][k]
    for b in ("reg", "post"):
        cell[b] = {k: v for k, v in cell[b].items() if v}
    rest = {k: v - known.get(k, 0) for k, v in old.items() if v > known.get(k, 0)}
    book["rest"] = {"n": rest, "levels": _levels(player, level, totals)}
    keys = [k for k in KEYS if not _num_key(totals, k)]
    if keys or not isinstance(post, dict):
        book["rest"]["open"] = {"level": level, "keys": keys, "post": not isinstance(post, dict)}


def _reopen(book, player, level, cell, before, totals):
    """The world's first report of keys it did not send at the conversion: games it now places at this level were in
    the old tally, so they leave the bucket. Once per key."""
    rest = book.get("rest") if isinstance(book.get("rest"), dict) else {}
    op = rest.get("open")
    if not isinstance(op, dict) or op.get("level") != level or not isinstance(rest.get("n"), dict):
        return
    keys, post = set(op.get("keys") or []), bool(op.get("post")) and isinstance(totals.get("post"), dict)
    for k in KEYS:
        d = (cell["reg"].get(k, 0) - before["reg"].get(k, 0) if k in keys and _num_key(totals, k) else 0) + \
            (cell["post"].get(k, 0) - before["post"].get(k, 0) if post else 0)
        if d > 0 and _num(rest["n"].get(k)):
            rest["n"][k] = max(0, int(rest["n"][k]) - d)
    rest["n"] = {k: v for k, v in rest["n"].items() if _num(v)}
    op.update(keys=[k for k in KEYS if k in keys and not _num_key(totals, k)], post=bool(op.get("post")) and not post)
    if not op["keys"] and not op["post"]:
        del rest["open"]
        rest["levels"] = _levels(player, level, totals)


def _book(player, level, totals, this):
    """His book, made on the first look. Returns (book, made just now)."""
    book = player.get("trait_book")
    if isinstance(book, dict) and isinstance(book.get("lv"), dict):
        book.setdefault("made", book.get("v"))
        book["v"] = BOOK_VERSION
        return book, False
    book = player["trait_book"] = {"v": BOOK_VERSION, "made": BOOK_VERSION, "lv": {}, "sims": [], "upto": None}
    sims = player.pop("tally_sims", None)
    book["sims"] = [s for s in sims if isinstance(s, str)][-KEEP_IDS:] if isinstance(sims, list) else []
    old = _whole(player.get("tally"))
    if old:
        _migrate(book, player, old, level, totals, this)
    for k in ("tally_base",):
        player.pop(k, None)
    return book, True


def _seq(seq):
    return int(seq) if isinstance(seq, (int, float)) and not isinstance(seq, bool) else None


def _seen(book, sim_id, seq):
    upto = _seq(book.get("upto"))
    if _seq(seq) is not None and upto is not None and _seq(seq) <= upto:
        return True
    return sim_id is not None and sim_id in (book.get("sims") or [])


def _mark(book, sim_id, seq):
    if _seq(seq) is not None:
        book["upto"] = max(_seq(seq), _seq(book.get("upto")) if _seq(book.get("upto")) is not None else _seq(seq))
    if sim_id is not None:
        book["sims"] = ([s for s in book.get("sims") or [] if s != sim_id] + [sim_id])[-KEEP_IDS:]


def _baseline(book, cell, level, totals, this):
    """The world's own totals never lower a count. Regular season totals for his whole career at this level, the
    season's double-doubles, stop and money games from its box scores, and this season's playoff lines."""
    reg = cell["reg"]
    for k in KEYS:
        if int(round(_num(totals.get(k)))) > reg.get(k, 0):
            reg[k] = int(round(totals[k]))
    post = _whole(totals.get("post"))
    for k, v in post.items():
        cell["post"][k] = max(cell["post"].get(k, 0), v)
    cell["ev_gp"] = max(cell["ev_gp"] + this.get("gp", 0), int(_num(totals.get("ev_gp"))))


def _rest(book):
    """The old tally's undated part: (counts, levels it may come from)."""
    rest = book.get("rest") if isinstance(book.get("rest"), dict) else {}
    levels = [lv for lv in rest.get("levels") or [] if lv in UNITS] if isinstance(rest.get("levels"), list) else []
    return _whole(rest.get("n")), levels or ["prep"]


def progress(player):
    """Seasons of progress per stat, exact: each level's whole count divided once by that level's unit. The old
    tally's undated part is priced at the level, among those it may come from, where it is worth the most."""
    book = player.get("trait_book") if isinstance(player.get("trait_book"), dict) else {}
    out = {t["stat"]: Fraction(0) for t in CATALOG.values()}
    for level, cell in sorted((book.get("lv") or {}).items()):
        if not isinstance(cell, dict):
            continue
        for b in ("reg", "post"):
            for stat in out:
                n = int(round(_num((cell.get(b) or {}).get(stat) if isinstance(cell.get(b), dict) else 0)))
                if n:
                    out[stat] += Fraction(n, unit(level, stat))
    rest, levels = _rest(book)
    for stat in out:
        if rest.get(stat):
            out[stat] += Fraction(rest[stat], min(unit(lv, stat) for lv in levels))
    return out


def _derive(player, book):
    tally = {k: 0 for k in KEYS}
    missing = {}
    for level, cell in sorted(book["lv"].items()):
        for b in ("reg", "post"):
            for k, v in cell[b].items():
                tally[k] += v
        if cell["reg"].get("gp", 0) > cell["ev_gp"]:
            missing[level] = cell["reg"]["gp"] - cell["ev_gp"]
    rest, levels = _rest(book)
    for k, v in rest.items():
        tally[k] += v
    if missing:
        _note(book, "events", {"games_unseen": missing})
    elif "events" in (book.get("est") or {}):
        del book["est"]["events"]
    if rest:
        _note(book, "old", {"undated": rest, "levels": levels})
    elif "old" in (book.get("est") or {}):
        del book["est"]["old"]
    player["tally"] = tally
    player["trait_prog"] = {stat: round(float(se), 4) for stat, se in progress(player).items()}


def tier_of(se):
    slack = 0 if isinstance(se, (int, Fraction)) else 1e-6
    return sum(1 for step in STEPS if se >= step - slack)


def settle(player, lines, sim_id, totals=None, counts=True, playoffs=False, seq=None):
    """Count the games, then hand out any trait or tier he just reached. A tier is never taken back. A sim already
    counted (by its number, or its id) is not counted again, so a re-run after a crash is safe. A line may carry its
    own phase; otherwise preseason (counts=False) is skipped and playoff lines (playoffs=True) are kept apart."""
    level = str(player.get("level") or "prep")
    default = "playoffs" if playoffs else "regular" if counts else "preseason"
    this = {"reg": {}, "post": {}}
    for line in lines or []:
        phase = (line.get("phase") if isinstance(line, dict) else None) or default
        if phase in ("regular", "playoffs") and played(line):
            add_line(this["reg" if phase == "regular" else "post"], line)
    totals = totals if isinstance(totals, dict) and totals else None
    book, made = _book(player, level, totals, this)
    if counts and _seen(book, sim_id, seq):
        if made:
            _derive(player, book)
        return list(player.get("traits_new") or [])
    cell = _cell(book, level)
    for b in ("reg", "post"):
        for k, v in this[b].items():
            cell[b][k] = cell[b].get(k, 0) + v
    if totals:
        before = {b: dict(cell[b]) for b in ("reg", "post")}
        _baseline(book, cell, level, totals, this["reg"])
        _reopen(book, player, level, cell, before, totals)
    else:
        cell["ev_gp"] += this["reg"].get("gp", 0)
    if counts:
        _mark(book, sim_id, seq)
    _derive(player, book)
    have = ensure(player, "traits", {})
    _number(player)
    fresh = []
    se = progress(player)
    for tid, trait in CATALOG.items():
        tier = tier_of(se[trait["stat"]])
        if tier > _held(player, tid):
            have[tid] = dict({"tier": tier, "sim": sim_id}, **_earned_n(have, tid))
            fresh.append({"id": tid, "name": trait["name"], "tier": tier, "label": TIERS[tier - 1],
                          "count": player["tally"].get(trait["stat"], 0), "what": trait["what"]})
    player["traits_new"] = fresh
    return fresh


def _number(player):
    """Old traits saved without an earned number get one, once, after every numbered one and in the order apply
    already used for them. Kept from then on, so nothing added later can move ahead of them."""
    have = player.get("traits") if isinstance(player.get("traits"), dict) else {}
    for tid in sorted((t for t, v in have.items() if isinstance(v, dict) and not _num_key(v, "n")),
                      key=lambda t: earned_order(player, t)):
        have[tid]["n"] = _earned_n(have, None)["n"]


def _earned_n(have, tid):
    """When he first earned it: kept through upgrades, and a new trait comes after every one he has."""
    row = have.get(tid)
    if isinstance(row, dict):
        return {"n": row["n"]} if _num_key(row, "n") else {}
    return {"n": 1 + max((int(v["n"]) for v in have.values() if _num_key(v, "n")), default=-1)}


def earned_order(player, tid):
    """Numbered traits in the order he earned them; any without a number after all of those, in catalog order."""
    row = (player.get("traits") or {}).get(tid)
    known = _num_key(row, "n")
    return (0 if known else 1, int(row["n"]) if known else 0, list(CATALOG).index(tid) if tid in CATALOG else len(CATALOG))


def slots(player):
    return SLOTS.get(player.get("level"), min(SLOTS.values()))


def auto_order(player):
    """All valid earned trait IDs sorted by best tier first, then earned order (default 0), then ID."""
    have = {t: v for t, v in (player.get("traits") or {}).items() if t in CATALOG and _held(player, t)}
    return sorted(have, key=lambda t: (-_held(player, t), have[t].get("n", 0), t))


def _loadout_on(player):
    return pacing.flag(player, "trait_loadout_v1")


def settle_trial(player, sim_id):
    """Update p.trait_trial after normal traits.settle when trait_loadout_v1 is enabled.
    Official awards always run first; any earned tier anywhere retires the preview permanently."""
    if not _loadout_on(player):
        return None
    if not isinstance(player.get("trait_book"), dict):
        return None
    trial = player.get("trait_trial")
    if not isinstance(trial, dict):
        trial = player["trait_trial"] = {"id": None, "first_key": None, "retired": False}
    if any(_held(player, t) >= 1 for t in CATALOG):
        trial["retired"] = True
        return trial
    if trial.get("retired"):
        return trial
    if trial.get("id") is None:
        se = progress(player)
        for tid, trait in CATALOG.items():
            if se[trait["stat"]] >= Fraction(1):
                trial["id"] = tid
                trial["first_key"] = sim_id
                break
    return trial


def active_preview(player):
    """The currently active preview trait ID, or None if disabled, retired, earned, missing book, or below 1 unit."""
    if not _loadout_on(player):
        return None
    if not isinstance(player.get("trait_book"), dict):
        return None
    if any(_held(player, t) >= 1 for t in CATALOG):
        return None
    trial = player.get("trait_trial")
    if not isinstance(trial, dict) or trial.get("retired"):
        return None
    tid = trial.get("id")
    if tid not in CATALOG:
        return None
    if progress(player)[CATALOG[tid]["stat"]] < Fraction(1):
        return None
    return tid


def valid_pin(player):
    """Return the active valid pinned trait ID when trait_loadout_v1 is enabled, else None.
    Consumes the validated claim-time pin in p.pacing when present."""
    if not _loadout_on(player):
        return None
    pac = player.get("pacing") if isinstance(player.get("pacing"), dict) else {}
    if "pin" in pac:
        pin = pac["pin"]
        return pin if (pin in CATALOG and _held(player, pin) > 0) else None
    pin = player.get("pinned_trait")
    if pin is None:
        return None
    if pin in CATALOG and _held(player, pin) > 0:
        return pin
    LOG.warning("Ignoring invalid pinned_trait %r for %s", pin, player.get("id"))
    return None


def effective_strength(player, tid):
    """Real tier (1..3) for an earned trait, 0.5 for an active preview, else 0."""
    tier = _held(player, tid)
    if tier > 0:
        return tier
    if tid == active_preview(player):
        return 0.5
    return 0


def worn(player):
    """Best tier first, then the one he earned first. With trait_loadout_v1 on, a valid pin takes slot 1,
    or an active preview fills one slot when no trait is earned."""
    order = auto_order(player)
    limit = slots(player)
    if not _loadout_on(player):
        return order[:limit]
    if order:
        pin = valid_pin(player)
        if pin and pin in order:
            order = [pin] + [t for t in order if t != pin]
        return order[:limit]
    prev = active_preview(player)
    return [prev] if prev and limit > 0 else []


def _cap(kind):
    """Worn traits that push the same thing stack up to STACK times the biggest single Gold."""
    caps = {}
    for trait in CATALOG.values():
        for k, step in trait.get(kind, {}).items():
            caps[k] = max(caps.get(k, 0), step * len(TIERS) * STACK)
    return caps


STACK = 1.25
CAPS = {"tend": _cap("tend"), "mods": _cap("mods")}
SHOOTING = ("acc3", "accMid", "accRim", "accPost", "draw")  # all of these push one thing: true shooting


def shooting_room(player, on):
    """Worn traits that make him a better shooter share one cap: together at most STACK Golds of shooting. The room
    goes in the order he earned them, so a later trait only gets what is left and never shrinks one he already had.
    Returns {trait: share of its shooting it really gives, 0 to 1}."""
    left, out = float(STACK), {}
    shooters = [t for t in on if any(k in SHOOTING for kind in ("tend", "mods") for k in CATALOG[t].get(kind, {}))]
    for tid in sorted(shooters, key=lambda t: earned_order(player, t)):
        want = effective_strength(player, tid) / len(TIERS)
        give = max(0.0, min(want, left))
        out[tid], left = (give / want if want else 1.0), left - give
    return out


def apply(sp, player, push=None):
    """Add his worn traits to a sim player. `push` is what his signature nodes already add ({"tend": {k: x},
    "mods": {k: +}}, see extras.node_push): the cap covers both, so traits only fill what is left under it and never
    take away what a node gives on its own."""
    scale, add = SCALE.get(player.get("level"), 1.0), {"tend": {}, "mods": {}}
    push = push if isinstance(push, dict) else {}
    on = worn(player)
    room = shooting_room(player, on)
    for tid in on:
        strength = effective_strength(player, tid)
        for kind in add:
            for k, step in CATALOG[tid].get(kind, {}).items():
                share = room.get(tid, 1.0) if k in SHOOTING else 1
                add[kind][k] = add[kind].get(k, 0) + step * strength * scale * share
    for k, v in add["tend"].items():
        node = (push.get("tend") or {}).get(k, 1.0) or 1.0
        factor = min(1 + min(v, CAPS["tend"][k]), max(1.0, (1 + CAPS["tend"][k]) / node))
        sp["tend"][k] = round(sp["tend"].get(k, 1.0) * factor, 3)
    if add["mods"]:
        mods = sp.setdefault("mods", {})
        for k, v in add["mods"].items():
            room = max(0.0, CAPS["mods"][k] - max(0.0, (push.get("mods") or {}).get(k, 0)))
            mods[k] = round(mods.get(k, 0) + min(v, room), 3)
    return sp


def injury_scale(player):
    scale = 1.0
    for tid in worn(player or {}):
        scale *= 1 - CATALOG[tid].get("injury", 0) * effective_strength(player, tid)
    return scale


def public(player):
    tally, level = player.get("tally") or {}, player.get("level")
    on = [t for t in worn(player) if _held(player, t) > 0]
    room = shooting_room(player, on)
    prog = player.get("trait_prog") if isinstance(player.get("trait_prog"), dict) else {}
    exact = progress(player) if isinstance(player.get("trait_book"), dict) else {}
    rows = []
    for tid, trait in CATALOG.items():
        stat, tier = trait["stat"], min(_held(player, tid), len(TIERS))
        se = exact.get(stat) if exact else Fraction(_num(prog.get(stat))).limit_denominator(10 ** 6)
        se, per = max(se, Fraction(STEPS[tier - 1] if tier else 0)), unit(level, stat)
        low, nxt = STEPS[tier - 1] if tier else 0, STEPS[tier] if tier < len(TIERS) else None
        pct = 100 if nxt is None else max(0, min(99, int((se - low) * 100 / (nxt - low))))
        rows.append({"id": tid, "name": trait["name"], "does": trait["does"], "what": trait["what"],
                     "noun": list(trait["noun"]), "count": tally.get(stat, 0), "season": per,
                     "tier": tier, "label": TIERS[tier - 1] if tier else "", "worn": tid in on,
                     "capped": room.get(tid, 1.0) < 1 - 1e-9,
                     "se": round(float(se), 2), "from_se": low, "next_se": nxt, "pct": pct,
                     "left": max(1, ceil((nxt - se) * per)) if nxt else None,
                     "next_label": TIERS[tier] if tier < len(TIERS) else ""})
    book = player.get("trait_book") if isinstance(player.get("trait_book"), dict) else {}
    return {"slots": slots(player), "level": level, "worn": on, "list": rows, "new": list(player.get("traits_new") or []),
            "estimate": bool(book.get("est"))}
