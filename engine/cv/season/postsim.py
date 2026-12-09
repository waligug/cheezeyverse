from . import cards as cards_mod
from . import challenges, journal as jr, points, tree as tree_mod, training
from .util import ensure


def _friends(uni):
    return [p for _, p in sorted(uni["players"].items()) if p["friend"] and p["status"] == "active"]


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
        results[f"{sim['sim_id']}:{p['id']}"] = dict(outcome, challenge=pick, player_id=p["id"])
        if outcome["passed"]:
            points.post(uni, [points.challenge_entry(sim["sim_id"], p["id"], pick, pool[pick]["tier"])])
    return {"evaluated": len(results)}


def step_growth(uni, sim, boxes, flags, content):
    for p in _friends(uni):
        if content.get("tree"):
            tree_mod.apply_pending(p, content["tree"])
        training.apply_sim_training(p, content["focuses"], content["sliders"])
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
    ctx = {"sims_in_season": sim.get("sims_in_season", 0), "contexts": sim.get("contexts", ())}
    next_id = sim["next_sim_id"]
    for p in _friends(uni):
        history = ensure(p, "challenge_history", [])
        p["challenge_offers"] = challenges.deal_offers(pool, p, next_id, history)
        history.append(p["challenge_offers"])
        del history[:-challenges.NO_REPEAT_SIMS]
        p.setdefault("week", {})["challenge_pick"] = None
        deal = cards_mod.deal_card(list(content["cards"].values()), p, next_id,
                                   sim["sim_no_global"], ctx)
        if deal:
            deals[deal["key"]] = deal
    return {}


POST_SIM_STEPS = (("pay", step_pay), ("challenges", step_challenges), ("growth", step_growth),
                  ("cards_settle", step_cards_settle), ("deal_next", step_deal_next))


def process_sim(uni, sim, boxes, flags, content, save):
    run_id = f"sim:{sim['sim_id']}"
    for name, fn in POST_SIM_STEPS:
        jr.run_step(uni, run_id, name, {"sim": sim["sim_id"], "step": name},
                    lambda work, fn=fn: fn(work, sim, boxes, flags, content), save)
    return uni["journal"][run_id]
