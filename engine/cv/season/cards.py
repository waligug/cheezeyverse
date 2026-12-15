import re

from .constants import RATING_MAX
from .points import make_entry
from .util import clamp, ensure, rng_for

DEAL_CHANCE = 1 / 3
FORCE_AFTER = 5
MIN_GAP = 1
ANSWER_WINDOW_SIMS = 3
CONTEXT_BIAS = 0.6


def eligible(card, player, ctx):
    if player["level"] not in card["level"]:
        return False
    if card.get("path") and card["path"] != player.get("path"):
        return False
    when = card.get("when", {})
    if ctx.get("sims_in_season", 0) < when.get("min_sims_in_season", 0):
        return False
    return role_fits(when.get("role", "any"), player.get("role", "bench")) and \
        (not when.get("context") or when["context"] in ctx.get("contexts", ()))


def role_fits(wanted, actual):
    if wanted == "any":
        return True
    return actual == "starter" if wanted == "starter" else actual in ("bench", "sixth_man")


def should_deal(player, sim_id, seed):
    state = ensure(player, "cards", {"seen": [], "since_deal": 0})
    gap = state["since_deal"]
    if gap < MIN_GAP:
        return False
    return gap >= FORCE_AFTER or rng_for(seed, "cardroll", sim_id, player["id"]).random() < DEAL_CHANCE


def deal_card(pool, player, sim_id, sim_no, ctx, seed="cv", fill=None):
    state = ensure(player, "cards", {"seen": [], "since_deal": 0})
    state["since_deal"] += 1
    if not should_deal(player, sim_id, seed):
        return None
    usable = sorted((c for c in pool if eligible(c, player, ctx)), key=lambda c: c["id"])
    if not usable:
        return None
    fresh = [c for c in usable if c["id"] not in state["seen"]]
    if not fresh:
        state["seen"] = [s for s in state["seen"] if s not in {c["id"] for c in usable}]
        fresh = usable
    rng = rng_for(seed, "cardpick", sim_id, player["id"])
    contextual = [c for c in fresh if c.get("when", {}).get("context")]
    card = rng.choice(contextual if contextual and rng.random() < CONTEXT_BIAS else fresh)
    state["seen"].append(card["id"])
    state["since_deal"] = 0
    return {"key": f"{sim_id}:{player['id']}:{card['id']}", "player_id": player["id"], "card_id": card["id"],
            "sim_id": sim_id, "deadline_sim_no": sim_no + ANSWER_WINDOW_SIMS, "status": "open",
            "answer": None, "filled": fill_card(card, (fill or (lambda c, p: {}))(card, player))}


SLOT = re.compile(r"\{(name|team|coach|rival|city)\}")


def fill_text(text, values):
    return SLOT.sub(lambda m: values.get(m.group(1), ""), text)


def fill_card(card, values):
    options = [dict(o, label=fill_text(o.get("label", ""), values), result=fill_text(o.get("result", ""), values))
               for o in card["options"]]
    return {"title": fill_text(card.get("title", ""), values), "body": fill_text(card.get("body", ""), values), "options": options}


def apply_effects(player, effects, sim_id=None, card_id="card"):
    ledger = []
    for name, delta in effects.get("ratings", {}).items():
        player["ratings"][name] = int(clamp(player["ratings"].get(name, 50) + delta, 1, RATING_MAX))
    tend = ensure(player, "tendencies", {})
    base = ensure(player, "base_tendencies", {})
    for name, delta in effects.get("tendencies", {}).items():
        base[name] = int(clamp(base.get(name, tend.get(name, 50)) + delta, 0, 100))
        tend[name] = int(clamp(tend.get(name, 50) + delta, 0, 100))
    sliders = ensure(player, "sliders", {})
    for style, delta in effects.get("sliders", {}).items():
        sliders[style] = int(clamp(sliders.get(style, 0) + delta, -2, 2))
    if effects.get("morale"):
        player["morale"] = int(clamp(player.get("morale", 50) + effects["morale"], 0, 100))
    if effects.get("fans"):
        player["fans"] = max(0, int(player.get("fans", 0)) + int(effects["fans"]))
    if effects.get("team_move"):
        player["wants_move"] = True
    if effects.get("points") and sim_id:
        ledger.append(make_entry(sim_id, player["id"], f"card:{card_id}", effects["points"]))
    return ledger


def resolve(deal, card, option_id, player, sim_no, ledger_sim_id):
    if deal["status"] != "open":
        return deal
    option = next((o for o in card["options"] if o["id"] == option_id), None)
    if option is None:
        raise ValueError(f"card {card['id']} has no option {option_id}")
    extra = apply_effects(player, option.get("effects", {}), ledger_sim_id, card["id"])
    deal.update(status="answered", answer=option_id, resolved_sim_no=sim_no, points_entries=extra)
    return deal


def settle(deals, cards, players, sim_no, sim_id):
    done = []
    for deal in deals:
        if deal["status"] != "open":
            continue
        card = cards[deal["card_id"]]
        player = players[deal["player_id"]]
        choice = deal.get("pending_answer")
        if choice is None and sim_no <= deal["deadline_sim_no"]:
            continue
        resolve(deal, card, choice or card["safe_option"], player, sim_no, sim_id)
        if choice is None:
            deal["status"] = "expired"
        done.append(deal)
    return done
