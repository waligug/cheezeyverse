"""Universe to the world: user-facing rows and events. Every write is safe to repeat."""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..season.points import CHALLENGE_PAY, refused
from ..season import progress_view
from ..store import rows
from . import fans_io, phases

KEEP_EVENT_IDS = 400
PLAYER_OWNED = ("declare_early", "sliders", "respec_until")  # cv2_declare_early and cv2_respec write these too
MIN_WINDOW = timedelta(hours=6)  # friends always get at least this long to set the next week


def next_run_at(config, now, slot=None):
    """run_hour on the day after this sim's own slot (not after whenever it happened to run, say past midnight),
    moved on a day at a time only while it would leave friends less than MIN_WINDOW. No slot: the day after now."""
    zone = ZoneInfo(config.timezone)
    day = (datetime.fromisoformat(slot) if slot else now).astimezone(zone).date() + timedelta(days=1)
    while datetime.combine(day, time(config.run_hour), zone) < now + MIN_WINDOW:
        day += timedelta(days=1)
    return datetime.combine(day, time(config.run_hour), zone).isoformat()


def db_ids(uni):
    return {p["id"]: p["db_id"] for p in uni["players"].values() if p.get("friend") and p.get("db_id")}


def push_ledger(hub, sim_db_id):
    uni, ids = hub.uni, db_ids(hub.uni)
    pending = [e for e in uni["ledger"].values() if not e.get("pushed") and not e.get("refused") and e["player_id"] in ids]
    for e in [e for e in pending if refused(e)]:
        print(f"ledger: dropped {e['key']} ({e.get('reason')}, {e.get('amount')} points); "
              f"a {e.get('reason', '').split(':')[0]} entry must be a payout, so it was never sent")
        e["refused"] = True
        pending.remove(e)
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
        ids = gw.put_deals(payload) or {}
        lost = [d["card_id"] for d in fresh if not ids.get((uni["players"][d["player_id"]]["db_id"], d["card_id"]))]
        if lost:
            raise RuntimeError(f"card writes came back without an id for {', '.join(lost)}; nothing was checkpointed")
        for d in fresh:
            d["db_id"] = ids[(uni["players"][d["player_id"]]["db_id"], d["card_id"])]
    done = [d for d in uni["deals"].values() if d["status"] != "open" and d.get("db_id") and not d.get("db_resolved")]
    got = gw.resolve_deals([{"id": d["db_id"], "result": rows.deal_result(d, content["cards"].get(d["card_id"]), d["status"])}
                            for d in done]) or set()
    lost = [str(d["db_id"]) for d in done if d["db_id"] not in got]
    if lost:
        raise RuntimeError(f"card resolutions were not confirmed for deal {', '.join(lost)}; nothing was checkpointed")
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
    out, sent = [], []
    for pid, offer in uni["offers"].items():
        friend = uni["players"].get(pid)
        if not friend or offer.get("pushed") or not friend.get("db_id"):
            continue
        out += [{"player_id": friend["db_id"], "team": o["team"], "sim_id": sim_db_id,
                 "pitch": college_pitch(uni, pitches, friend, o["team"]),
                 "details": {"score": o["score"]}} for o in offer["options"]]
        sent.append(offer)
    hub.gateway.put_college_offers(out)
    for offer in sent:
        offer["pushed"] = True


def push_contract_offers(hub, sim_db_id):
    uni, out, sent = hub.uni, [], []
    for pid, offer in uni.get("contract_offers", {}).items():
        friend = uni["players"].get(pid)
        if not friend or offer.get("pushed") or not friend.get("db_id"):
            continue
        out += [{"player_id": friend["db_id"], "season": offer["season"], "team": o["team"], "salary": o["salary"],
                 "years": o["years"], "sim_id": sim_db_id} for o in offer["options"]]
        sent.append(offer)
    if out:
        hub.gateway.put_contract_offers(out)
    for offer in sent:
        offer["pushed"] = True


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
    offers, updates, offered, moved = [], {}, [], []
    for pid, req in sorted(uni.get("move_requests", {}).items()):
        friend = uni["players"].get(pid) or {}
        if not friend.get("db_id"):
            continue
        if req["offers"] and not req.get("offers_pushed"):
            offers += [{"player_id": friend["db_id"], "request_id": req["db_id"], "season": req["season"], "team": o["team"],
                        "kind": req["kind"], "sim_id": sim_db_id,
                        "details": {k: o[k] for k in ("now", "would_be", "friends", "score")}} for o in req["offers"]]
            offered.append(req)
        if req["status"] != req.get("pushed"):
            updates[req["db_id"]] = {"status": req["status"], "result": req.get("result") or {}}
            moved.append((req, req["status"]))
    if offers:
        hub.gateway.put_transfer_offers(offers)
    for req in offered:
        req["offers_pushed"] = True
    if updates:
        hub.gateway.update_move_requests(updates)
    for req, status in moved:
        req["pushed"] = status


def player_payload(p):
    """The row update for one friend and its stamp; None when the last acknowledged write already says this. Fields
    the friend can also set on the site go out only when the engine changed them, so a later choice is never undone:
    changed from the row read at the claim, or from the last write for a field it does not read."""
    update = rows.player_update(p)
    stamp = json.dumps(update, sort_keys=True)
    read = p.get("row_read") or {}
    behind = any(f in read and f in update and update[f] != read[f] for f in PLAYER_OWNED)
    if p.get("pushed_state") == stamp and not behind:
        return None, stamp
    last = json.loads(p["pushed_state"]) if p.get("pushed_state") else {}
    for field in PLAYER_OWNED:
        seen = read if field in read else last
        if field in update and field in seen and update[field] == seen[field]:
            del update[field]
    return update, stamp


def push_players(hub):
    updates, sent = {}, []
    for p in hub.uni["players"].values():
        if p.get("friend") and p.get("db_id"):
            update, stamp = player_payload(p)
            if update is not None:
                updates[p["db_id"]] = update
                sent.append((p, stamp, rows.player_ratings(p)))
    check_receipts(updates, hub.gateway.update_players(updates) if updates else {})
    for p, stamp, ratings in sent:
        p["pushed_state"], p["ratings_last"] = stamp, ratings


def same(got, sent):
    """The database's copy of a sent value: numbers may come back as decimals and times in another offset."""
    if isinstance(got, dict) and isinstance(sent, dict):
        return got.keys() == sent.keys() and all(same(got[k], sent[k]) for k in sent)
    if isinstance(got, list) and isinstance(sent, list):
        return len(got) == len(sent) and all(map(same, got, sent))
    if {type(got), type(sent)} <= {int, float}:
        return float(got) == float(sent)
    if isinstance(got, str) and isinstance(sent, str) and got != sent:
        try:
            return datetime.fromisoformat(got) == datetime.fromisoformat(sent)
        except ValueError:
            return False
    return got == sent


def check_receipts(updates, got):
    """Every player row sent must come back, by id, holding what was sent; otherwise nothing is stamped."""
    got, bad = got if isinstance(got, dict) else {}, []
    for pid, sent in updates.items():
        row = got.get(pid)
        wrong = [f for f in sorted(sent) if row is not None and not same(row.get(f), sent[f])]
        if row is None or wrong:
            bad.append(f"{pid} ({'no row came back' if row is None else ', '.join(wrong) + ' differ'})")
    if bad:
        raise RuntimeError(f"player writes were not confirmed: {'; '.join(bad)}; nothing was checkpointed")


def flush_events(hub):
    uni = hub.uni
    done = uni.setdefault("events_done", [])
    logged = hub.events.ids() if hasattr(hub.events, "ids") else set()  # written before a crash lost events_done
    for event in uni.get("events", []):
        if event["id"] not in done and event["id"] not in logged:
            hub.events.emit(event["type"], event["id"], **event["payload"])
            done.append(event["id"])
    uni["events"] = []
    del done[:-KEEP_EVENT_IDS]


def sync_out(hub, step, next_plan, summary):
    """Every row, then a saved checkpoint, then the finish. Friends can act once the sim is done, so a retry after the
    checkpoint only finishes: it never writes the same rows again over what friends did since."""
    uni, gw = hub.uni, hub.gateway
    sim_db_id = uni["db"]["sims"][step.key]
    if (uni["db"].get("outbound") or {}).get("key") != step.key:
        push_ledger(hub, sim_db_id)
        push_college_offers(hub, sim_db_id)
        push_contract_offers(hub, sim_db_id)
        push_draft(hub)
        push_news(hub, sim_db_id)
        push_moves(hub, sim_db_id)
        fans_io.push(hub, sim_db_id)
        progress_view.finalize_friends(uni, step.key)
        push_players(hub)
        reads = hasattr(gw, "sim_row")
        slot = (gw.sim_row(sim_db_id) or {}).get("scheduled_at") if reads else None
        scheduled = next_run_at(hub.config, hub.now(), slot)  # the next week opens only once the player rows are written
        next_id = gw.schedule_sim(rows.DB_SIM_KIND.get(next_plan["phase"], next_plan["phase"]), next_plan["season"],
                                  next_plan["number"], scheduled, uni.get("sim_no_global", 0) + 1)
        row = gw.sim_row(next_id) if reads else None
        if reads and row is None:
            raise RuntimeError(f"the next sim {next_id} could not be read back; its time is not known")
        uni["db"]["sims"][next_plan["key"]] = next_id
        uni["db"]["next_sim_at"] = row.get("scheduled_at") if row else scheduled  # the database's time, never a guess
        push_offers_and_deals(hub, sim_db_id, next_id, step.key, next_plan["key"])
        uni["db"]["outbound"] = {"key": step.key, "next_id": next_id, "next_at": uni["db"]["next_sim_at"]}
        hub.save()
    finish(hub, gw, sim_db_id, summary)


def finish(hub, gw, sim_db_id, summary):
    """Done only when the database says so, for this run (cv2_finish_sim). A late finish (a recovery) leaves the next
    row a real window: under six hours left moves it, same id, to the next slot, and the saved deadline follows."""
    reads, run = hasattr(gw, "sim_row"), getattr(gw, "_claimer", None)
    summary = dict(summary, run=run) if run else summary
    slot = (gw.sim_row(sim_db_id) or {}).get("scheduled_at") if reads else None
    next_id = (hub.uni["db"].get("outbound") or {}).get("next_id")  # the database must still have exactly this next row
    try:
        result, problem = gw.finish_sim(sim_db_id, "done", summary, next_run_at(hub.config, hub.now(), slot), next_id), None
    except Exception as exc:  # the reply may be lost after the finish landed: read what the database says
        result, problem = None, exc
    if not result and reads:
        row = gw.sim_row(sim_db_id)
        if not row or row.get("status") != "done" or (run and (row.get("summary") or {}) != summary):
            if problem is not None:
                raise problem
            raise RuntimeError(f"finishing sim {sim_db_id} changed nothing and it is {row and row.get('status')}, not done")
    elif problem is not None:
        raise problem
    row = gw.sim_row(next_id) if reads and next_id else None
    if row is not None and row.get("status") == "scheduled":
        hub.uni["db"]["next_sim_at"] = row.get("scheduled_at")  # moved or not, the database's time
        hub.uni["db"]["outbound"]["next_at"] = row.get("scheduled_at")
