"""Friends: the characters people made on the site, their reserve seats and what the saves still need."""
from __future__ import annotations

import hashlib
import json

from ..runner.protocols import Change
from ..store.rows import friend_from_row, friend_id, sync_from_row
from ..season.seats import league_teams
from .savenames import ascii_name

SLOT_KEYS = ("fid", "name", "first", "last", "dob", "height", "weight")


def friends_of(uni, **where):
    return [p for _, p in sorted(uni["players"].items()) if p.get("friend")
            and all(p.get(k) == v for k, v in where.items())]


def free_slot(uni, league, tid):
    return next((s for s in uni["slots"].get(league, {}).get(tid, []) if not s["claimed_by"]), None)


def claim_slot(uni, friend, league, tid):
    slots = uni["slots"].get(league, {}).get(tid, [])
    slot = next((s for s in slots if s["claimed_by"] == friend["id"]), None) or free_slot(uni, league, tid)
    if slot is None:
        return None
    slot["claimed_by"] = friend["id"]
    friend["slot"] = {"league": league, "team": tid, **{k: slot.get(k) for k in SLOT_KEYS}}
    return slot


def seats_on(uni, league, tid):
    return sum(1 for s in uni["slots"].get(league, {}).get(tid, []) if not s["claimed_by"])


def pull_friends(hub):
    uni, gateway = hub.uni, hub.gateway
    current = uni["db"].get("current")
    weeks = gateway.week(current["id"]) if current else {}
    deals = {d["db_id"]: d for d in uni["deals"].values() if d.get("db_id")}
    for row in gateway.live_players():
        pid = friend_id(row["id"])
        friend = uni["players"].get(pid)
        if friend is None:
            friend = uni["players"][pid] = friend_from_row(row, hub.seed)
        sync_from_row(friend, row, weeks.get(row["id"]))
        for d in row["deals"]:
            deal = deals.get(d["id"])
            if deal and d.get("answer") and deal["status"] == "open":
                deal["pending_answer"] = d["answer"]
        pick = friend.get("college_pick")
        offer = uni["offers"].get(pid)
        if pick and offer and any(o["team"] == pick for o in offer["options"]):
            offer["pick"] = pick
        want = friend.get("contract_pick") or {}
        deal = uni.get("contract_offers", {}).get(pid)
        if deal and want.get("season") == deal["season"] and any(o["team"] == want.get("team") for o in deal["options"]):
            deal["pick"] = want["team"]
    uni["declares"] = sorted(p["id"] for p in friends_of(uni, level="college") if p.get("declare_early"))
    if getattr(hub.config, "engine", "") == "zengm":
        from ..zengm.game import ensure_seats  # the prep seats must exist before anyone is seated in one
        ensure_seats(hub, "prep")
    for friend in place_new_friends(uni):
        alert(hub, f"unplaced:{friend['id']}", friend, "every prep team is out of reserve seats, so "
              f"{friend['name']} is still waiting for a team")
    hub.pulled = True


def place_new_friends(uni):
    waiting = []
    for friend in friends_of(uni, status="pending"):
        if friend.get("slot"):
            continue
        teams = [t for t in league_teams(uni, "prep") if seats_on(uni, "prep", t)]
        teams.sort(key=lambda t: (-seats_on(uni, "prep", t), t))
        if teams and claim_slot(uni, friend, "prep", teams[0]):
            friend["status"], friend["level"], friend["team"] = "active", "prep", teams[0]
        else:
            waiting.append(friend)
    return waiting


def alert(hub, key, friend, error):
    sim = (hub.uni.get("planned") or {}).get("key")
    hub.events.emit("sim_failed", f"{sim}:{key}", sim_id=sim, step="seats", error=error,
                    player_id=friend["id"], name=friend["name"], resumable=True)


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:10]


def deltas(friend):
    saved = friend["save"]["synced"]
    out = {}
    for part in ("ratings", "potentials", "tendencies"):
        diff = {k: v - saved[part].get(k, 0) for k, v in friend.get(part, {}).items() if v != saved[part].get(k, 0)}
        if diff:
            out[part] = diff
    if saved.get("height") is not None and friend.get("height") != saved["height"]:
        out["height"] = friend["height"]
    return out


def birth_date(uni, friend):
    if not friend.get("dob"):
        digest = int(hashlib.sha256(friend["id"].encode()).hexdigest(), 16)
        year = uni["calendar"]["season"] - friend.get("age", 14)
        friend["dob"] = f"{digest % 12 + 1}/{digest // 12 % 28 + 1}/{year}"
    return friend["dob"]


def stamp_payload(uni, friend, league):
    slot = friend["slot"]
    first, last = ascii_name(friend["first"]), ascii_name(friend["last"])
    return {"pid": friend["id"], "league": league, "team": friend["team"], "slot": slot, "first": first, "last": last,
            "name": f"{first} {last}", "dob": birth_date(uni, friend), "position": friend["pos"],
            "height": friend["height"], "weight": friend["weight"], "jersey": friend.get("jersey"),
            "ratings": dict(friend["ratings"]), "potentials": dict(friend["potentials"]),
            "tendencies": dict(friend.get("tendencies", {}))}


def vacate_payload(friend, saved, needs=None):
    return {"pid": friend["id"], "league": saved["league"], "slot": saved["slot"], "fid": saved.get("fid"),
            "name": saved.get("name") or friend["name"], "dob": saved.get("dob"), "needs": needs}


def changes_for(uni, league, problems=None):
    problems = [] if problems is None else problems
    out = []
    for friend in friends_of(uni):
        saved, here = friend.get("save"), friend["level"] == league and friend["status"] == "active"
        for old in friend.get("vacate_due", []):
            if old["league"] == league:
                out.append(("vacate", f"vacate:{friend['id']}:{league}", vacate_payload(friend, old)))
        if saved and saved["league"] == league and not here:
            moving = friend["status"] == "active"
            needs = f"stamp:{friend['id']}:{friend['level']}:" if moving else None
            out.append(("vacate", f"vacate:{friend['id']}:{league}", vacate_payload(friend, saved, needs)))
        elif here and (not saved or saved["league"] != league):
            if not claim_slot(uni, friend, league, friend["team"]):
                problems.append((friend, f"{friend['name']} has no reserve seat on {friend['team']} ({league}); "
                                         "he stays where he is until one opens"))
                continue
            out.append(("stamp", f"stamp:{friend['id']}:{league}:{friend['team']}", stamp_payload(uni, friend, league)))
        elif here:
            diff = deltas(friend)
            if diff:
                payload = {"pid": friend["id"], "league": league, "team": friend["team"], "slot": saved["slot"],
                           "fid": saved.get("fid"), "name": saved.get("name") or friend["name"], "dob": saved.get("dob"),
                           **{("height" if k == "height" else f"d_{k}"): v for k, v in diff.items()}}
                out.append(("sync", f"sync:{friend['id']}:{_hash(diff)}", payload))
    return [Change(cid, kind, payload) for kind, cid, payload in out]


def finish_change(uni, change_kind, payload):
    friend = uni["players"].get(payload["pid"])
    if friend is None:
        return
    league = payload["league"]
    if change_kind == "stamp":
        old = friend.get("save")
        if old and old["league"] != league:
            friend.setdefault("vacate_due", []).append(old)
        friend["save"] = {"league": league, "team": payload["team"], "slot": payload["slot"],
                          "fid": payload["slot"].get("fid"), "name": payload["name"], "dob": payload["dob"],
                          "synced": {"ratings": dict(payload["ratings"]), "potentials": dict(payload["potentials"]),
                                     "tendencies": dict(payload["tendencies"]), "height": payload["height"]}}
    elif change_kind == "sync":
        synced = friend["save"]["synced"]
        for part in ("ratings", "potentials", "tendencies"):
            for key, delta in payload.get(f"d_{part}", {}).items():
                synced[part][key] = synced[part].get(key, 0) + delta
        if "height" in payload:
            synced["height"] = payload["height"]
    elif change_kind == "vacate":
        seat = payload["slot"]
        for slot in uni["slots"].get(league, {}).get(seat["team"], []):
            if slot["claimed_by"] == friend["id"]:
                slot["claimed_by"] = None
        friend["vacate_due"] = [s for s in friend.get("vacate_due", []) if s["league"] != league]
        if friend.get("save") and friend["save"]["league"] == league:
            friend["save"] = None
