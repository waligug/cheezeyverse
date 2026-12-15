"""Universe to the world: user-facing rows and events. Every write is safe to repeat."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ..season.points import CHALLENGE_PAY
from ..store import rows
from . import fans_io, phases

KEEP_EVENT_IDS = 400


def next_run_at(config, now):
    local = now.astimezone(ZoneInfo(config.timezone))
    tomorrow = (local + timedelta(days=1)).replace(hour=config.run_hour, minute=0, second=0, microsecond=0)
    return tomorrow.isoformat()


def db_ids(uni):
    return {p["id"]: p["db_id"] for p in uni["players"].values() if p.get("friend") and p.get("db_id")}


def push_ledger(hub, sim_db_id):
    uni, ids = hub.uni, db_ids(hub.uni)
    pending = [e for e in uni["ledger"].values() if not e.get("pushed") and e["player_id"] in ids]
    hub.gateway.add_ledger(sim_db_id, [rows.ledger_row(ids[e["player_id"]], e) for e in pending])
    for e in pending:
        e["pushed"] = True


def push_offers_and_deals(hub, sim_db_id, next_db_id, sim_key, next_key):
    uni, gw, content = hub.uni, hub.gateway, hub.content
    friends = [p for p in uni["players"].values() if p.get("friend") and p.get("db_id") and p["status"] == "active"]
    gw.put_challenge_offers(next_db_id, [r for p in friends for r in rows.challenge_offer_rows(p, content["challenges"])])
    results = []
    for key, res in sorted(uni.get("challenge_results", {}).items()):
        if key.startswith(f"{sim_key}:"):
            friend = uni["players"][res["player_id"]]
            tier = res["tier"]
            results.append(rows.challenge_result_row(friend, res, tier, CHALLENGE_PAY[tier]))
    gw.put_challenge_results(sim_db_id, results)
    fresh = [d for d in uni["deals"].values() if not d.get("db_id") and d["sim_id"] == next_key]
    if fresh:
        payload = [rows.deal_row(uni["players"][d["player_id"]], d, d["filled"], sim_db_id) for d in fresh]
        ids = gw.put_deals(payload)
        for d in fresh:
            d["db_id"] = ids.get((uni["players"][d["player_id"]]["db_id"], d["card_id"]))
    done = [d for d in uni["deals"].values() if d["status"] != "open" and d.get("db_id") and not d.get("db_resolved")]
    gw.resolve_deals([{"id": d["db_id"], "result": rows.deal_result(d, content["cards"][d["card_id"]], d["status"])} for d in done])
    for d in done:
        d["db_resolved"] = True


def college_pitch(uni, pitches, friend, team):
    lines = pitches.get(team) or []
    if not lines:
        return f"{uni['teams'][team]['name']} see you as a {friend['pos']} who can play right away."
    line = lines[sum(map(ord, team + friend["name"])) % len(lines)]
    return line.replace("{pos}", friend["pos"]).replace("{name}", friend["name"].split()[0])


def push_college_offers(hub, sim_db_id):
    uni = hub.uni
    pitches = hub.content.get("college_pitches", {})
    out = []
    for pid, offer in uni["offers"].items():
        friend = uni["players"].get(pid)
        if not friend or offer.get("pushed") or not friend.get("db_id"):
            continue
        out += [{"player_id": friend["db_id"], "team": o["team"], "sim_id": sim_db_id,
                 "pitch": college_pitch(uni, pitches, friend, o["team"]),
                 "details": {"score": o["score"]}} for o in offer["options"]]
        offer["pushed"] = True
    hub.gateway.put_college_offers(out)


def push_contract_offers(hub, sim_db_id):
    uni, out = hub.uni, []
    for pid, offer in uni.get("contract_offers", {}).items():
        friend = uni["players"].get(pid)
        if not friend or offer.get("pushed") or not friend.get("db_id"):
            continue
        out += [{"player_id": friend["db_id"], "season": offer["season"], "team": o["team"], "salary": o["salary"],
                 "years": o["years"], "sim_id": sim_db_id} for o in offer["options"]]
        offer["pushed"] = True
    if out:
        hub.gateway.put_contract_offers(out)


def push_draft(hub):
    uni, ids = hub.uni, db_ids(hub.uni)
    for season, state in uni.get("draft_state", {}).items():
        for level in ("prep", "college"):
            marker = f"{level}:{state['status']}"
            if state.get("pushed", {}).get(level) == marker or level not in state.get("board", {}):
                continue
            board = [{"rank": b["rank"], "player_id": ids.get(b["player_id"]), "name": b["name"],
                      "grade": {"grade": b["grade"], "ovr": b["ovr"], "pot": b["pot"], "note": b["note"]}} for b in state["board"][level]]
            picks = _pick_rows(uni, state, level, ids) if state["status"] == "done" else []
            hub.gateway.put_draft(int(season), level, board, picks)
            state.setdefault("pushed", {})[level] = marker


def _pick_rows(uni, state, level, ids):
    if level == "college":
        return [{"round": p["round"], "pick": p["pick"], "team": p["team"], "player_id": ids.get(p["player"]),
                 "name": uni["players"][p["player"]]["name"]} for p in state["picks"]]
    return [{"round": 1, "pick": i, "team": uni["players"][pid]["team"], "player_id": ids.get(pid),
             "name": uni["players"][pid]["name"]} for i, pid in enumerate(state["signing"], 1)]


def push_news(hub, sim_db_id):
    ids = db_ids(hub.uni)
    pending = [n for n in hub.uni["news"] if not n.get("pushed")]
    hub.gateway.add_news([{"key": n["key"], "kind": n["kind"], "headline": n["headline"], "sim_id": sim_db_id,
                           "player_id": ids.get(n.get("player_id")), "data": n.get("values", {})} for n in pending])
    for n in pending:
        n["pushed"] = True


def push_moves(hub, sim_db_id):
    uni = hub.uni
    if not uni.get("moves_enabled"):
        return
    offers, updates = [], {}
    for pid, req in sorted(uni.get("move_requests", {}).items()):
        friend = uni["players"].get(pid) or {}
        if not friend.get("db_id"):
            continue
        if req["offers"] and not req.get("offers_pushed"):
            offers += [{"player_id": friend["db_id"], "request_id": req["db_id"], "season": req["season"], "team": o["team"],
                        "kind": req["kind"], "sim_id": sim_db_id,
                        "details": {k: o[k] for k in ("now", "would_be", "friends", "score")}} for o in req["offers"]]
            req["offers_pushed"] = True
        if req["status"] != req.get("pushed"):
            updates[req["db_id"]] = {"status": req["status"], "result": req.get("result") or {}}
            req["pushed"] = req["status"]
    if offers:
        hub.gateway.put_transfer_offers(offers)
    if updates:
        hub.gateway.update_move_requests(updates)


def push_players(hub):
    updates = {}
    for p in hub.uni["players"].values():
        if p.get("friend") and p.get("db_id"):
            update = rows.player_update(p)
            stamp = json.dumps(update, sort_keys=True)
            if p.get("pushed_state") != stamp:
                updates[p["db_id"]] = update
                p["pushed_state"] = stamp
                p["ratings_last"] = rows.player_ratings(p)
    hub.gateway.update_players(updates)


def flush_events(hub):
    uni = hub.uni
    done = uni.setdefault("events_done", [])
    for event in uni.get("events", []):
        if event["id"] not in done:
            hub.events.emit(event["type"], event["id"], **event["payload"])
            done.append(event["id"])
    uni["events"] = []
    del done[:-KEEP_EVENT_IDS]


def sync_out(hub, step, next_plan, summary):
    uni, gw = hub.uni, hub.gateway
    sim_db_id = uni["db"]["sims"][step.key]
    scheduled = next_run_at(hub.config, hub.now())
    next_id = gw.schedule_sim(rows.DB_SIM_KIND.get(next_plan["phase"], next_plan["phase"]), next_plan["season"],
                              next_plan["number"], scheduled, uni.get("sim_no_global", 0) + 1)
    uni["db"]["sims"][next_plan["key"]] = next_id
    uni["db"]["next_sim_at"] = scheduled
    push_ledger(hub, sim_db_id)
    push_offers_and_deals(hub, sim_db_id, next_id, step.key, next_plan["key"])
    push_college_offers(hub, sim_db_id)
    push_contract_offers(hub, sim_db_id)
    push_draft(hub)
    push_news(hub, sim_db_id)
    push_moves(hub, sim_db_id)
    fans_io.push(hub, sim_db_id)
    push_players(hub)
    gw.finish_sim(sim_db_id, "done", summary)
