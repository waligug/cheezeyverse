"""Brand deals: fans turn into sponsors. Offers come from content/brand_deals.json by fan tier, a picked deal pays points
every sim for a few sims, has an optional bonus goal sized to the player's own games (the quest machinery) and gives a
small national fan bump (fans.deal_exposure).

Economy: a sim's game pay is points.FLAT_PAY (10) plus about 5 more on average (bonuses, a challenge, workload), so
TYPICAL_GAME_PAY = 15. A deal pays 1-2 a sim in prep, 1-2 in college and 2-3 in pro, plus a 1-2 point bonus when the
goal is hit (tuned to about even odds). PAY_CAP keeps everything from brands in one sim at 2 / 3 / 4 points (13%, 20%,
27% of game pay), even for a pro holding two deals."""
from __future__ import annotations

import json
from functools import lru_cache

from ..config import REPO
from . import points, quests
from .challenges import evaluate
from .fans import emit, enabled, friends
from .util import rng_for

TYPICAL_GAME_PAY = points.FLAT_PAY + 5
GOAL_ODDS = 0.5
GOAL_BAND = (0.25, 0.8)
KEEP_PAID_SIMS = 3
KEEP_DONE = 12
RECENT_SIMS = 6


@lru_cache(maxsize=None)
def load_catalog(path=REPO / "content" / "brand_deals.json"):
    return json.loads(path.read_text(encoding="utf-8"))


def catalog(content):
    return (content or {}).get("brand_deals") or load_catalog()


def rules(content):
    return catalog(content)["rules"]


def book(player):
    b = player.setdefault("brand", {})
    b.setdefault("deals", {})
    b.setdefault("recent", [])
    return b


def tier_of(rule, level, fans):
    return sum(1 for need in rule["tiers"].get(level, []) if fans >= need)


def open_deals(player, status):
    return [d for _, d in sorted(book(player)["deals"].items()) if d["status"] == status]


def goal_for(goal, player):
    """The bonus target: the value of his stat he reaches in a game about half the time, from his own recent games."""
    if not goal:
        return None
    lines = quests.lines_for(player, None)
    n = goal.get("n", 1)
    if len(lines) >= quests.MIN_HISTORY:
        tpl = {"stat": goal["stat"], "mode": "game", "op": ">="}
        dist = quests.game_dist(lines, goal["stat"])
        fits = [(abs(p - GOAL_ODDS), -v) for v, _, p in quests.targets(tpl, dist, quests.games_next(player))
                if v >= 1 and GOAL_BAND[0] <= p <= GOAL_BAND[1]]
        if fits:
            n = -min(fits)[1]
    text = goal["text"].replace("{n}", str(n)).replace("{s}", "" if n == 1 else "s")
    return {"text": text, "bonus": int(goal.get("bonus", 1)),
            "stat_check": {"stat": goal["stat"], "op": ">=", "value": n, "games": 1, "window": "sim"}}


def make_offers(uni, player, sim, content):
    rule, brands = rules(content), catalog(content)["brands"]
    level, fans_now = player.get("level"), int(player.get("fans", 0))
    tier = tier_of(rule, level, fans_now)
    b = book(player)
    sim_no = int(sim.get("sim_no_global", 0))
    if not tier or open_deals(player, "offered") or len(open_deals(player, "active")) >= rule["slots"].get(level, 1):
        return []
    if sim_no < b.get("next_offer_no", 0):
        return []
    taken = {d["brand"] for d in b["deals"].values() if d["status"] in ("offered", "active")}
    recent = {r["brand"] for r in b["recent"] if r["no"] > sim_no - RECENT_SIMS}
    pool = sorted((x for x in brands if x["level"] == level and x["tier"] <= tier and x["id"] not in taken),
                  key=lambda x: x["id"])
    pool = [x for x in pool if x["id"] not in recent] or pool
    rng = rng_for("cv", "brand", sim["sim_id"], player["id"])
    picked = []
    while pool and len(picked) < rule["offer_count"]:
        weights = [3 if x["tier"] == tier else 1 for x in pool]
        roll, at = rng.random() * sum(weights), 0
        for x, w in zip(pool, weights):
            at += w
            if roll <= at:
                picked.append(pool.pop(pool.index(x)))
                break
    made = []
    for x in sorted(picked, key=lambda x: (-x["tier"], x["id"])):
        key = f"{sim['sim_id']}:{player['id']}:{x['id']}"
        b["deals"][key] = {"key": key, "brand": x["id"], "name": x["name"], "pitch": x.get("pitch", ""), "level": level,
                           "tier": x["tier"], "pay": x["pay"], "sims": x["sims"], "sims_left": x["sims"],
                           "exposure": x["exposure"], "goal": goal_for(x.get("goal"), player), "status": "offered",
                           "offered_sim": sim["sim_id"], "offered_no": sim_no, "expires_no": sim_no + rule["offer_sims"],
                           "paid": 0, "goals_hit": 0, "paid_sims": [], "dirty": True}
        b["recent"] = (b["recent"] + [{"brand": x["id"], "no": sim_no}])[-12:]
        made.append(key)
    if made:
        b["next_offer_no"] = sim_no + rule["offer_sims"] + rule["cooldown_sims"]
    return made


def adopt(uni, player, deal):
    """What the site did since the last sim: a pick turns an offer active, a drop ends a deal."""
    seen = deal.get("db_status")
    if seen == "active" and deal["status"] == "offered":
        deal.update(status="active", sims_left=deal["sims"], dirty=True)
        text = f"{player['name']} signs with {deal['name']}."
        emit(uni, f"brand:{deal['key']}", "brand_deal_signed", player_id=player["id"], name=player["name"],
             brand=deal["name"], pay=deal["pay"], sims=deal["sims"], level=player.get("level"), text=text)
        uni.setdefault("news", []).append({"key": f"brand:{deal['key']}", "kind": "brand", "player_id": player["id"],
                                           "headline": text, "values": {"brand": deal["name"]}})
    elif seen in ("dropped", "passed") and deal["status"] in ("offered", "active"):
        deal["status"] = seen


def pay_deals(uni, player, sim, lines, content):
    cap = rules(content)["pay_cap"].get(player.get("level"), 2)
    room, entries = cap, []
    for deal in open_deals(player, "active"):
        if sim["sim_id"] in deal["paid_sims"]:
            continue
        hit = bool(deal.get("goal")) and evaluate(deal["goal"], lines)["passed"]
        base = min(deal["pay"], room)
        room -= base
        bonus = min(deal["goal"]["bonus"], room) if hit else 0
        room -= bonus
        if base:
            entries.append(points.make_entry(sim["sim_id"], player["id"], f"brand_deal:{deal['brand']}", base))
        if bonus:
            entries.append(points.make_entry(sim["sim_id"], player["id"], f"brand_bonus:{deal['brand']}", bonus))
        deal["paid"] += base + bonus
        deal["goals_hit"] += 1 if hit else 0
        deal["sims_left"] -= 1
        deal["paid_sims"] = (deal["paid_sims"] + [sim["sim_id"]])[-KEEP_PAID_SIMS:]
        deal["last_goal"] = hit
        if deal["sims_left"] <= 0:
            deal["status"] = "done"
        deal["dirty"] = True
    return points.post(uni, entries)


def expire(player, sim):
    for deal in open_deals(player, "offered"):
        if int(sim.get("sim_no_global", 0)) >= deal["expires_no"] or deal.get("level", player.get("level")) != player.get("level"):
            deal.update(status="expired", dirty=True)


def prune(player):
    b = book(player)
    ended = [k for k, d in sorted(b["deals"].items(), key=lambda kv: kv[1]["offered_no"])
             if d["status"] not in ("offered", "active") and not d.get("dirty") and d.get("db_id")]
    for key in ended[:-KEEP_DONE]:
        del b["deals"][key]


def step_brand_pay(uni, sim, boxes, flags, content):
    if not enabled(uni):
        return {}
    paid = 0
    for p in friends(uni):
        for deal in list(book(p)["deals"].values()):
            adopt(uni, p, deal)
        paid += len(pay_deals(uni, p, sim, boxes.get(p["id"], []), content))
        expire(p, sim)
        prune(p)
    return {"entries": paid}


def step_brand_offers(uni, sim, boxes, flags, content):
    if not enabled(uni):
        return {}
    return {"offers": sum(len(make_offers(uni, p, sim, content)) for p in friends(uni))}
