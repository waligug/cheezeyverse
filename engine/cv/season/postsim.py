from . import cards as cards_mod
from . import deals, fans
from . import challenges, journal as jr, moments, moves, points, quests, traits, tree as tree_mod, training, trust
from . import stories
from .util import ensure, identity

AWARD_PAY = {"major": 25, "all_league": 12, "all_defense": 8, "all_rookie": 8}
PLAYOFF_WIN_PAY = 3
WORKLOAD_PER = 3
WORKLOAD_CAP = 20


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


def challenge_spec(player, pick, pool):
    return player.get("challenge_specs", {}).get(pick) or pool[pick]


def step_challenges(uni, sim, boxes, flags, content):
    pool = content["challenges"]
    results = uni.setdefault("challenge_results", {})
    for p in _friends(uni):
        pick = p.get("week", {}).get("challenge_pick")
        if pick not in p.get("challenge_offers", []):
            continue
        if not had_games(sim, p, boxes.get(p["id"], [])):  # dealt before the no-games rule: void, not a miss
            p["challenge_offers"] = []
            continue
        spec = challenge_spec(p, pick, pool)
        outcome = challenges.evaluate(spec, boxes.get(p["id"], []))
        if not outcome["passed"] and challenges.short_of_games(spec, team_games(sim, p, boxes.get(p["id"], []))):
            p["challenge_offers"] = []  # his team played fewer games than it needed: called off, not a miss
            continue
        key = f"{sim['sim_id']}:{p['id']}"
        results[key] = dict(outcome, challenge=pick, player_id=p["id"], tier=spec["tier"], text=spec["text"],
                            points=points.CHALLENGE_PAY[spec["tier"]] if outcome["passed"] else 0)
        pay = 0
        if outcome["passed"]:
            entry = points.challenge_entry(sim["sim_id"], p["id"], pick, spec["tier"])
            pay = entry["amount"] if points.post(uni, [entry]) else 0
        emit(uni, f"{sim['sim_id']}:challenge:{p['id']}", "challenge_result", player_id=p["id"], name=p["name"],
             challenge=spec["text"], tier=spec["tier"], passed=outcome["passed"], points=pay)
    return {"evaluated": len(results)}


def had_games(sim, p, lines):
    """A line of his, or a game of his team's in this sim. Without either a game challenge could not be played."""
    return bool(lines) or any(p.get("team") in (g.get("home"), g.get("away")) for g in sim.get("games") or []
                              if isinstance(g, dict) and g.get("league", p.get("level")) == p.get("level"))


def team_games(sim, p, lines):
    """How many games his team played this sim: its games in the sim's list, or his lines when the list is missing."""
    ids = {g.get("id") or (g.get("day"), g.get("home")) for g in sim.get("games") or [] if isinstance(g, dict)
           and g.get("league", p.get("level")) == p.get("level") and p.get("team") in (g.get("home"), g.get("away"))}
    return max(len(ids), len(lines))


def step_growth(uni, sim, boxes, flags, content):
    for p in _friends(uni):
        fresh = tree_mod.apply_pending(p, content["tree"]) if content.get("tree") else []
        p["last_nodes"] = [content["tree"]["nodes"][n].get("name", n) for n in fresh]
        col = training.TrainingCollector(p, sim["sim_id"])
        p["last_gains"] = training.apply_sim_training(p, content["training"], content["sliders"], collector=col)["ratings"]
        p["training_last"] = col.snapshot(p)
    return {}


def step_trust(uni, sim, boxes, flags, content):
    """The coach judges the sim: his ask, how the friend played next to his peers, and whether he showed up."""
    paid = 0
    for p in _friends(uni):
        rows, pay = trust.settle_sim(p, boxes.get(p["id"], []), sim.get("trust_peers", {}).get(p["id"]),
                                     p.get("week"), sim["sim_id"])
        if pay:
            paid += len(points.post(uni, [points.make_entry(sim["sim_id"], p["id"], "coach_ask", pay)]))
        cards_mod.refresh_room(p, (uni.get("calendar") or {}).get("season"), content.get("training"))
    return {"entries": paid}


def step_traits(uni, sim, boxes, flags, content):
    """Preseason games do not count, the same as in the sim's own season totals. Progress is weighed at the level
    he played these games in, which is his level now: moves happen between sims. Each line takes its game's phase."""
    earned = 0
    days = {(g.get("league"), g.get("day")): g.get("phase") for g in sim.get("games") or [] if isinstance(g, dict)}
    for p in _friends(uni):
        phase = (sim.get("league_phases") or {}).get(p.get("level"))
        lines = [dict(l, phase=days[(p.get("level"), l.get("day"))]) if (p.get("level"), l.get("day")) in days else l
                 for l in boxes.get(p["id"], [])]
        fresh = traits.settle(p, lines, sim["sim_id"], (sim.get("totals") or {}).get(p["id"]),
                              phase != "preseason", phase == "playoffs", seq=sim.get("sim_no_global"))
        traits.settle_trial(p, sim["sim_id"])
        earned += len(fresh)
        for t in fresh:
            emit(uni, f"{sim['sim_id']}:trait:{p['id']}:{t['id']}", "trait_earned", player_id=p["id"], name=p["name"],
                 trait=t["name"], tier=t["label"], count=t["count"], what=t["what"])
    return {"earned": earned}


def injury_is_his(values, p, uni):
    """By save id and league when the news has them. Older news only had a name, so the team must match too."""
    if values.get("fid"):
        return identity(p) == (values.get("league"), str(values["fid"]))
    team = (uni.get("teams") or {}).get(p.get("team"))
    return values.get("name") == p["name"] and bool(team) and values.get("team") == stories.full_name(team)


def moment_extra(uni, sim, p, content):
    """Things that are new this sim. The first look only takes stock, so nothing old is announced as news."""
    marks = p.setdefault("moment_marks", {})
    active = [d for _, d in sorted(deals.book(p)["deals"].items()) if d["status"] == "active"]
    signed = [d for d in active if d["key"] not in marks["brands"]] if "brands" in marks else []
    marks["brands"] = (marks.get("brands", []) + [d["key"] for d in active if d["key"] not in marks.get("brands", [])])[-20:]
    hurt = next((str(n["values"].get("injury", "")).lower() for n in sim.get("news", []) if n.get("kind") == "injury"
                 and injury_is_his(n.get("values") or {}, p, uni)), None)
    hurt = hurt or next((str(l["injury"]).lower() for l in (sim.get("boxes") or {}).get(p["id"], []) if l.get("injury")), None)
    fresh = hurt if hurt and hurt != marks.get("injury") else None
    marks["injury"] = hurt
    return {"challenge": uni.get("challenge_results", {}).get(f"{sim['sim_id']}:{p['id']}"),
            "had_offers": bool(p.get("challenge_offers")), "gains": p.pop("last_gains", None),
            "nodes": p.pop("last_nodes", None), "brand": signed[0]["name"] if signed else None, "injury": fresh,
            "hurt": bool(hurt)}


def step_cards_settle(uni, sim, boxes, flags, content):
    deals = uni.setdefault("deals", {})
    for p in _friends(uni):
        if content.get("tree") and p.get("applied_nodes"):
            tree_mod.recompute_slider_ranges(p, content["tree"])
        cards_mod.repair_sliders(p)
    done = cards_mod.settle(sorted(deals.values(), key=lambda d: str(d.get("key"))), content["cards"], uni["players"],
                            sim["sim_no_global"], sim["sim_id"], (uni.get("calendar") or {}).get("season"),
                            content.get("training"))
    for deal in done:
        points.post(uni, deal.get("points_entries", []))
    return {"settled": len(done)}


def step_deal_next(uni, sim, boxes, flags, content):
    deals = uni.setdefault("deals", {})
    pool = list(content["challenges"].values())
    templates = content.get("quest_templates")
    next_id = sim["next_sim_id"]
    fill = content.get("filler")
    for p in _friends(uni):
        history = ensure(p, "challenge_history", [])
        found = moments.detect(p, boxes.get(p["id"], []), flags.get(p["id"], {}), sim, uni.get("teams", {}),
                               moment_extra(uni, sim, p, content))
        p["moments"] = [{"id": m["id"], "facts": m["facts"]} for m in found]
        quests.remember_games(p, boxes.get(p["id"], []))
        track_workload(p, uni["calendar"]["season"], boxes.get(p["id"], []))
        ahead, basis = games_outlook(uni, sim, p)
        specs = quests.deal(templates, p, next_id, history, sim.get("peer_lines", {}).get(p["id"]),
                            games=ahead, basis=basis) if templates and ahead else {}
        if len(specs) == len(challenges.TIERS):
            p["challenge_specs"] = specs
            p["challenge_offers"] = list(specs)
        elif not ahead:  # no games for his team next sim (offseason, out of the playoffs): nothing to play for
            p.pop("challenge_specs", None)
            p["challenge_offers"] = []
        else:  # only what he can finish in the games ahead
            p["challenge_specs"] = challenges.deal(pool, p, next_id, history, ahead, basis=basis)
            p["challenge_offers"] = list(p["challenge_specs"])
        history.append(p["challenge_offers"])
        del history[:-challenges.NO_REPEAT_SIMS]
        p.setdefault("week", {})["challenge_pick"] = None
        trust.deal_ask(p, next_id, content["training"]["focuses"], ahead)
        deal = cards_mod.deal_card(list(content["cards"].values()), p, next_id, sim["sim_no_global"], found,
                                   fill=(lambda card, player: fill(card, player, uni)) if fill else None)
        if deal:
            deals[deal["key"]] = deal
            emit(uni, f"{next_id}:card:{p['id']}", "card_dealt", player_id=p["id"], name=p["name"],
                 title=deal["filled"]["title"])
    return {}


def games_outlook(uni, sim, p):
    """His team's games in the next sim and how sure that number is: "scheduled" from fixtures ingest filed
    (games_next), "minimum" in the playoffs (one game is all an elimination series promises), else "estimate"
    from recent sims. None in his league's offseason or once his team is out of the playoffs. Ingest files who is
    still alive (playoff_alive); old saves without it fall back to the games."""
    count = games_ahead(uni, sim, p)
    if not count:
        return 0, "scheduled"
    fixed = ((sim.get("games_next") or {}).get(p.get("level")) or {}).get(p.get("team"))
    if fixed is not None:
        return int(fixed), "scheduled"
    after = ((uni.get("rec") or {}).get(sim.get("sim_id")) or {}).get("after") or {}
    league = p.get("level")
    nxt = ((after.get("leagues") or {}).get(league) or {}).get("phase") or after.get("phase")
    return (1, "minimum") if nxt == "playoffs" else (count, "estimate")


def games_ahead(uni, sim, p):
    """The usual guess at his team's games next sim, 0 when there are none."""
    after = ((uni.get("rec") or {}).get(sim.get("sim_id")) or {}).get("after") or {}
    league = p.get("level")
    nxt = ((after.get("leagues") or {}).get(league) or {}).get("phase") or after.get("phase")
    if nxt == "offseason" or "offseason" in (sim.get("contexts") or []) or league in (sim.get("champion") or {}):
        return 0
    alive = (sim.get("playoff_alive") or {}).get(league)
    if nxt == "playoffs" and alive is not None and p.get("team") not in alive:
        return 0
    if nxt == "playoffs" and (sim.get("league_phases") or {}).get(league) == "playoffs" and not any(
            g.get("phase") == "playoffs" and p.get("team") in (g.get("home"), g.get("away"))
            for g in sim.get("games", []) if g.get("league", league) == league):
        return 0
    return quests.games_next(p)


def track_workload(player, season, lines):
    work = player.setdefault("workload", {}).setdefault(str(season), {"gp": 0, "gs": 0})
    played = [l for l in lines if challenges.on_floor(l)]
    work["gp"] += len(played)
    work["gs"] += sum(1 for l in played if l.get("gs"))


def workload_bonus(work):
    return min(WORKLOAD_CAP, (work.get("gp", 0) + work.get("gs", 0)) // WORKLOAD_PER)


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
        bonus = workload_bonus(p.get("workload", {}).get(str(season), {}))
        if bonus:
            entries.append(points.make_entry(sim["sim_id"], p["id"], "workload", bonus))
        if wins.get(str(season), {}).get(p.get("team")):
            entries.append(points.make_entry(sim["sim_id"], p["id"], "playoff_wins",
                                             PLAYOFF_WIN_PAY * wins[str(season)][p["team"]]))
        paid += len(points.post(uni, entries))
    return {"entries": paid}


def step_move_watch(uni, sim, boxes, flags, content):
    return moves.step_watch(uni, sim, boxes, content.get("progress"))


POST_SIM_STEPS = (("pay", step_pay), ("challenges", step_challenges), ("growth", step_growth), ("trust", step_trust),
                  ("traits", step_traits),
                  ("cards_settle", step_cards_settle), ("deal_next", step_deal_next), ("move_watch", step_move_watch))
POST_SIM_STEPS += (("brand_pay", deals.step_brand_pay), ("fans", fans.step_fans),
                   ("brand_offers", deals.step_brand_offers))


def process_sim(uni, sim, boxes, flags, content, save):
    run_id = f"sim:{sim['sim_id']}"
    steps = POST_SIM_STEPS + ((("award_pay", step_award_pay),) if sim.get("pays_awards") else ())
    for name, fn in steps:
        jr.run_step(uni, run_id, name, {"sim": sim["sim_id"], "step": name},
                    lambda work, fn=fn: fn(work, sim, boxes, flags, content), save)
    return uni["journal"][run_id]
