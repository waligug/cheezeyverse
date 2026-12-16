import re

from .constants import RATING_MAX
from . import trust
from .points import key_for, make_entry
from .training import age_mult, raise_potential, rating_mult, slider_range
from .util import clamp, ensure, rng_for

MIN_GAP = 1
ANSWER_WINDOW_SIMS = 3
SEASON_GROWTH = 3.0
SEASON_POINTS = 3
LEGACY_SAFE = ("aaabacaccaacaabbbccaaaaacbabcaacbaaaacbaabcabaaababaacacacbacbaaabaabbabcabbabbabbbabbbbcbbaababaaba"
               "cbbababbbbaaaaaaaccabbaaaacaabaccbbbbabcccbabbacbacbbbbcabaaccbcbbcaaabcacaaaaabcacabaaaaacccbbaaaba")


def eligible(card, player, moment_ids):
    if player["level"] not in card["level"]:
        return False
    if card.get("path") and card["path"] != player.get("path"):
        return False
    return card.get("when", {}).get("moment") in moment_ids


def deal_card(pool, player, sim_id, sim_no, moments, seed="cv", fill=None):
    """One card a sim, always about something he really did. The moment is drawn by weight, with moments that
    still have an unseen card counted first, so a rare night beats the standing ones and nothing repeats early."""
    state = ensure(player, "cards", {"seen": [], "since_deal": 0})
    state["since_deal"] += 1
    if state["since_deal"] < MIN_GAP or not moments:
        return None
    by_moment = {m["id"]: m for m in moments}
    usable, still_open = {}, set(state.get("open") or [])  # settle() lists his open cards just before this
    for card in sorted(pool, key=lambda c: c["id"]):
        if eligible(card, player, by_moment) and card["id"] not in still_open:
            usable.setdefault(card["when"]["moment"], []).append(card)
    if not usable:
        return None
    seen = set(state["seen"])
    fresh = {mid: [c for c in cs if c["id"] not in seen] for mid, cs in usable.items()}
    if not any(fresh.values()):
        state["seen"] = [s for s in state["seen"] if s not in {c["id"] for cs in usable.values() for c in cs}]
        fresh = usable
    rng = rng_for(seed, "cardpick", sim_id, player["id"])
    choices = sorted(mid for mid, cs in fresh.items() if cs)
    mid = rng.choices(choices, weights=[by_moment[m]["weight"] for m in choices])[0]
    card = rng.choice(fresh[mid])
    state["seen"].append(card["id"])
    state["since_deal"] = 0
    values = dict((fill or (lambda c, p: {}))(card, player), **by_moment[mid]["facts"])
    return {"key": f"{sim_id}:{player['id']}:{card['id']}", "player_id": player["id"], "card_id": card["id"],
            "sim_id": sim_id, "deadline_sim_no": sim_no + ANSWER_WINDOW_SIMS, "status": "open", "moment": mid,
            "safe": card["safe_option"], "answer": None, "filled": fill_card(card, values)}


SLOT = re.compile(r"\{([a-z_]+)\}")


def fill_text(text, values):
    return SLOT.sub(lambda m: str(values.get(m.group(1), "")), text)


def fill_card(card, values):
    options = [dict(o, **{k: fill_text(o.get(k, ""), values) for k in ("label", "result", "lesson")}) for o in card["options"]]
    return {"title": fill_text(card.get("title", ""), values), "body": fill_text(card.get("body", ""), values), "options": options}


def apply_effects(player, effects, sim_id=None, card_id="card", title=""):
    ledger = []
    for name, delta in effects.get("ratings", {}).items():
        player["ratings"][name] = int(clamp(player["ratings"].get(name, 50) + delta, 1, RATING_MAX))
        raise_potential(player, name)
    tend = ensure(player, "tendencies", {})
    base = ensure(player, "base_tendencies", {})
    for name, delta in effects.get("tendencies", {}).items():
        base[name] = int(clamp(base.get(name, tend.get(name, 50)) + delta, 0, 100))
        tend[name] = int(clamp(tend.get(name, 50) + delta, 0, 100))
    sliders = ensure(player, "sliders", {})
    for style, delta in effects.get("sliders", {}).items():
        span = slider_range(player, style)
        sliders[style] = int(clamp(sliders.get(style, 0) + delta, span["lo"], span["hi"]))
    if effects.get("morale"):
        player["morale"] = int(clamp(player.get("morale", 50) + effects["morale"], 0, 100))
    if effects.get("fans"):
        player["fans"] = max(0, int(player.get("fans", 0)) + int(effects["fans"]))
    if effects.get("trust"):
        trust.bump(player, effects["trust"], "card", f"Choice card: {title}" if title else "Your answer to a choice card.",
                   {"card": card_id})
    if effects.get("team_move"):
        player["wants_move"] = True
    pts = effects.get("points")
    if sim_id and type(pts) is int and pts > 0:  # cards only ever pay; the ledger refuses to go below zero
        ledger.append(make_entry(sim_id, player["id"], f"card:{card_id}", pts))
    return ledger


def repair_sliders(player):
    """A slider saved outside the range he has unlocked (an old card did that) goes back to its nearest edge."""
    sliders = player.get("sliders") or {}
    for style, value in sliders.items():
        if isinstance(value, (int, float)):
            span = slider_range(player, style)
            sliders[style] = int(clamp(value, span["lo"], span["hi"]))
    return sliders


def _budget(player, season):
    budget = player.get("card_growth") if isinstance(player.get("card_growth"), dict) else {}
    if budget.get("season") != season or not isinstance(budget.get("used"), (int, float)):
        return {"season": season, "used": 0.0, "n": 0}
    n = budget.get("n") if isinstance(budget.get("n"), int) else int(budget["used"] > 0)  # old saves: spent means not first
    return dict(budget, n=n)


def point_cost(player, rating, budget, rules):
    """What a +1 costs from his budget now, or None when it does not fit. The first point of a season costs at most
    the whole budget, so everyone not maxed gets one. Never more than SEASON_POINTS."""
    if rating >= RATING_MAX or budget["n"] >= SEASON_POINTS:
        return None
    scale = age_mult(rules, player.get("age") or 20) * rating_mult(rules, rating) if rules else 1.0
    cost = 1.0 / scale if scale > 0 else SEASON_GROWTH + 1
    cost = min(cost, SEASON_GROWTH) if budget["n"] == 0 else cost
    return cost if budget["used"] + cost <= SEASON_GROWTH + 1e-9 else None


def budget_view(player, season, rules):
    """For the page, before he answers: which ratings a card could still raise this season."""
    budget, ratings = _budget(player, season), player.get("ratings") or {}
    room = {k: point_cost(player, v, budget, rules) is not None for k, v in sorted(ratings.items())
            if isinstance(v, (int, float)) and not isinstance(v, bool)}
    return {"season": season, "max": SEASON_POINTS, "used": round(budget["used"], 3), "points": budget["n"], "room": room}


def refresh_room(player, season, rules):
    player["card_room"] = budget_view(player, season, rules)
    return player["card_room"]


def card_growth(player, effects, season=None, rules=None):
    """Rating points from cards share one budget a season. A point costs more the older and better he is, the same
    way training slows down. A point over budget becomes +1 mood, and the effects say which ratings were capped."""
    gains = {k: v for k, v in effects.get("ratings", {}).items() if v > 0}
    if not gains:
        return effects
    budget = _budget(player, season)
    ratings, capped = dict(effects.get("ratings", {})), {}
    for name, delta in sorted(gains.items()):
        ratings[name] = 0
        for _ in range(int(delta)):
            cost = point_cost(player, player["ratings"].get(name, 50) + ratings[name], budget, rules)
            if cost is not None:
                budget["used"] = round(budget["used"] + cost, 6)
                budget["n"] += 1
                ratings[name] += 1
            else:
                capped[name] = capped.get(name, 0) + 1
    player["card_growth"] = budget
    if "card_room" in player:
        refresh_room(player, season, rules)
    if not capped:
        return effects
    traded = any(ratings[k] for k in gains)
    ratings = {k: v for k, v in ratings.items() if v and (traded or v > 0)}
    return dict(effects, ratings=ratings, morale=effects.get("morale", 0) + sum(capped.values()), capped=capped)


def options_of(deal, card=None):
    """The options he was actually shown. A deal keeps its own copy, so rewriting a card never changes an open one."""
    return (deal.get("filled") or {}).get("options") or (card or {}).get("options", [])


def safe_of(deal, card=None):
    options = options_of(deal, card)
    if deal.get("safe"):
        return deal["safe"]
    if not (deal.get("filled") or {}).get("options"):
        return card["safe_option"]
    num = re.fullmatch(r"cc_(\d{3})", str(deal.get("card_id", "")))
    legacy = LEGACY_SAFE[int(num.group(1)) - 1] if num and 1 <= int(num.group(1)) <= len(LEGACY_SAFE) else None
    if legacy and any(o.get("id") == legacy for o in options):
        return legacy
    harmless = lambda e: e.get("points", 0) >= 0 and e.get("morale", 0) >= 0 and e.get("trust", 0) >= 0 \
        and all(v >= 0 for v in e.get("ratings", {}).values())
    gain = lambda e: max(e.get("points", 0), 0) + 2 * sum(v for v in e.get("ratings", {}).values() if v > 0)
    ranked = sorted(options, key=lambda o: (not harmless(o.get("effects", {})), gain(o.get("effects", {})), o["id"]))
    return ranked[0]["id"]


def resolve(deal, card, option_id, player, sim_no, ledger_sim_id, season=None, rules=None):
    if deal["status"] != "open":
        return deal
    option = next((o for o in options_of(deal, card) if o["id"] == option_id), None)
    if option is None:
        raise ValueError(f"card {deal['card_id']} has no option {option_id}")
    effects = card_growth(player, option.get("effects", {}), season, rules)
    before = dict(player.get("sliders") or {})
    extra = apply_effects(player, effects, ledger_sim_id, deal["card_id"], (deal.get("filled") or {}).get("title") or "")
    for entry in extra if deal.get("key") else []:  # two deals of one card settling together pay twice
        entry["key"] = key_for(ledger_sim_id, player["id"], f"card:{deal['key']}")
    if effects.get("capped"):
        deal["capped"] = effects["capped"]
    if effects.get("sliders"):  # a step past his unlocked range did not happen
        moved = {s: player["sliders"].get(s, 0) - before.get(s, 0) for s in effects["sliders"]}
        effects = dict(effects, sliders={s: d for s, d in moved.items() if d})
    deal.update(status="answered", answer=option_id, resolved_sim_no=sim_no, points_entries=extra, applied=effects)
    return deal


def settle(deals, cards, players, sim_no, sim_id, season=None, rules=None):
    done = []
    for deal in deals:
        if deal["status"] != "open":
            continue
        card = cards.get(deal["card_id"])
        player = players[deal["player_id"]]
        choice = deal.get("pending_answer")
        if choice is None and sim_no < deal["deadline_sim_no"]:  # answers close when the deadline sim starts
            continue
        resolve(deal, card, choice or safe_of(deal, card), player, sim_no, sim_id, season, rules)
        if choice is None:
            deal["status"] = "expired"
        done.append(deal)
    still_open = {}
    for deal in deals:
        if deal["player_id"] in players:
            still_open.setdefault(deal["player_id"], set()).update([deal["card_id"]] if deal["status"] == "open" else [])
    for pid, ids in still_open.items():
        ensure(players[pid], "cards", {"seen": [], "since_deal": 0})["open"] = sorted(ids)
    return done
