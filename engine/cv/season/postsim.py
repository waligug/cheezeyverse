from . import cards as cards_mod
from . import challenges, journal as jr, points, tree as tree_mod, training
from .util import ensure, identity

AWARD_PAY = {"major": 25, "all_league": 12, "all_defense": 8, "all_rookie": 8}
PLAYOFF_WIN_PAY = 3


def _friends(uni):
    return [p for _, p in sorted(uni["players"].items()) if p["friend"] and p["status"] == "active"]


def emit(uni, event_id, type, **payload):
    if all(e["id"] != event_id for e in uni.setdefault("events", [])):
        uni["events"].append({"id": event_id, "type": type, "payload": payload})


def step_pay(uni, sim, boxes, flags, content):
    paid = 0
    for p in _friends(uni):
        summary = points.summarize(boxes.get(p["id"], []), flags.get(p["id"]))
        entries = points.sim_pay(sim["sim_id"], p["id"], summary, p.get("points_per_sim", 0))
        paid += len(points.post(uni, entries))
    return {"entries": paid}


def step_challenges(uni, sim, boxes, flags, content):
    pool = content["challenges"]
    results = uni.setdefault("challenge_results", {})
    for p in _friends(uni):
        pick = p.get("week", {}).get("challenge_pick")
        if pick not in p.get("challenge_offers", []):
            continue
        outcome = challenges.evaluate(pool[pick], boxes.get(p["id"], []))
        key = f"{sim['sim_id']}:{p['id']}"
        results[key] = dict(outcome, challenge=pick, player_id=p["id"], tier=pool[pick]["tier"])
        pay = 0
        if outcome["passed"]:
            entry = points.challenge_entry(sim["sim_id"], p["id"], pick, pool[pick]["tier"])
            pay = entry["amount"] if points.post(uni, [entry]) else 0
        emit(uni, f"{sim['sim_id']}:challenge:{p['id']}", "challenge_result", player_id=p["id"], name=p["name"],
             challenge=pool[pick]["text"], tier=pool[pick]["tier"], passed=outcome["passed"], points=pay)
    return {"evaluated": len(results)}


def step_growth(uni, sim, boxes, flags, content):
    for p in _friends(uni):
        if content.get("tree"):
            tree_mod.apply_pending(p, content["tree"])
        training.apply_sim_training(p, content["training"], content["sliders"])
    return {}


def step_cards_settle(uni, sim, boxes, flags, content):
    deals = uni.setdefault("deals", {})
    done = cards_mod.settle(list(deals.values()), content["cards"], uni["players"],
                            sim["sim_no_global"], sim["sim_id"])
    for deal in done:
        points.post(uni, deal.get("points_entries", []))
    return {"settled": len(done)}


def step_deal_next(uni, sim, boxes, flags, content):
    deals = uni.setdefault("deals", {})
    pool = list(content["challenges"].values())
    next_id = sim["next_sim_id"]
    fill = content.get("filler")
    for p in _friends(uni):
        history = ensure(p, "challenge_history", [])
        p["challenge_offers"] = challenges.deal_offers(pool, p, next_id, history)
        history.append(p["challenge_offers"])
        del history[:-challenges.NO_REPEAT_SIMS]
        p.setdefault("week", {})["challenge_pick"] = None
        ctx = {"sims_in_season": sim.get("sims_in_season", 0),
               "contexts": tuple(sim.get("contexts", ())) + tuple(sim.get("player_ctx", {}).get(p["id"], ()))}
        deal = cards_mod.deal_card(list(content["cards"].values()), p, next_id, sim["sim_no_global"], ctx,
                                   fill=(lambda card, player: fill(card, player, uni)) if fill else None)
        if deal:
            deals[deal["key"]] = deal
            emit(uni, f"{next_id}:card:{p['id']}", "card_dealt", player_id=p["id"], name=p["name"],
                 title=deal["filled"]["title"])
    return {}


def step_award_pay(uni, sim, boxes, flags, content):
    season = uni["calendar"]["season"]
    wins = uni.get("playoff_wins", {})
    paid = 0
    for p in _friends(uni):
        entries = []
        for award in uni.get("season_awards", {}).get(str(season), []):
            if identity(p) and identity(p) == (award.get("league"), str(award.get("fid"))):
                entries.append(points.make_entry(sim["sim_id"], p["id"], f"award:{award['award']}",
                                                 AWARD_PAY.get(award["group"], 5)))
        if wins.get(str(season), {}).get(p.get("team")):
            entries.append(points.make_entry(sim["sim_id"], p["id"], "playoff_wins",
                                             PLAYOFF_WIN_PAY * wins[str(season)][p["team"]]))
        paid += len(points.post(uni, entries))
    return {"entries": paid}


POST_SIM_STEPS = (("pay", step_pay), ("challenges", step_challenges), ("growth", step_growth),
                  ("cards_settle", step_cards_settle), ("deal_next", step_deal_next))


def process_sim(uni, sim, boxes, flags, content, save):
    run_id = f"sim:{sim['sim_id']}"
    steps = POST_SIM_STEPS + ((("award_pay", step_award_pay),) if sim.get("pays_awards") else ())
    for name, fn in steps:
        jr.run_step(uni, run_id, name, {"sim": sim["sim_id"], "step": name},
                    lambda work, fn=fn: fn(work, sim, boxes, flags, content), save)
    return uni["journal"][run_id]
