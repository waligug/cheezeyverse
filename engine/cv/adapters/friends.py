"""Friends: the characters people made on the site. Pull their rows into the universe, give new ones a
reserve seat on a prep team, and work out what the save still has to learn about each of them."""
from __future__ import annotations

import hashlib
import json

from ..runner.protocols import Change
from ..store.rows import friend_from_row, friend_id, sync_from_row
from ..season.seats import league_teams


def friends_of(uni, **where):
    return [p for _, p in sorted(uni["players"].items()) if p.get("friend")
            and all(p.get(k) == v for k, v in where.items())]


def free_slot(uni, league, tid):
    return next((s for s in uni["slots"].get(league, {}).get(tid, []) if not s["claimed_by"]), None)


def claim_slot(uni, friend, league, tid):
    """The friend's team if it has a free seat, else the emptiest other team in the league."""
    held = next((s for s in uni["slots"].get(league, {}).get(tid, []) if s["claimed_by"] == friend["id"]), None)
    if held:
        friend["slot"] = {"league": league, "team": tid, **{k: held[k] for k in ("name", "first", "last", "dob", "height", "weight")}}
        return held
    order = [tid] + sorted((t for t in league_teams(uni, league) if t != tid),
                           key=lambda t: (sum(1 for s in uni["slots"][league][t] if s["claimed_by"]), t))
    for candidate in order:
        slot = free_slot(uni, league, candidate)
        if slot:
            slot["claimed_by"] = friend["id"]
            friend["team"], friend["level"] = candidate, league
            friend["slot"] = {"league": league, "team": candidate, **{k: slot[k] for k in ("name", "first", "last", "dob", "height", "weight")}}
            return slot
    return None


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
    uni["declares"] = sorted(p["id"] for p in friends_of(uni, level="college") if p.get("declare_early"))
    place_new_friends(uni)
    hub.pulled = True


def place_new_friends(uni):
    for friend in friends_of(uni, status="pending"):
        if friend.get("slot"):
            continue
        teams = sorted(league_teams(uni, "prep"), key=lambda t: (sum(1 for s in uni["slots"]["prep"][t] if s["claimed_by"]), t))
        if teams and claim_slot(uni, friend, "prep", teams[0]):
            friend["status"] = "active"


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:10]


def deltas(friend):
    saved = friend["save"]["synced"]
    out = {}
    for part in ("ratings", "potentials", "tendencies"):
        diff = {k: v - saved[part].get(k, 0) for k, v in friend.get(part, {}).items() if v != saved[part].get(k, 0)}
        if diff:
            out[part] = diff
    return out


def stamp_payload(friend, league):
    slot = friend["slot"]
    return {"pid": friend["id"], "league": league, "team": friend["team"], "slot": slot, "first": friend["first"],
            "last": friend["last"], "position": friend["pos"], "height": friend["height"], "weight": friend["weight"],
            "jersey": friend.get("jersey"), "ratings": dict(friend["ratings"]), "potentials": dict(friend["potentials"]),
            "tendencies": dict(friend.get("tendencies", {}))}


def changes_for(uni, league):
    out = []
    for friend in friends_of(uni):
        saved, here = friend.get("save"), friend["level"] == league and friend["status"] == "active"
        if saved and saved["league"] == league and not here:
            out.append(("vacate", f"vacate:{friend['id']}:{league}", {"pid": friend["id"], "league": league, "slot": saved["slot"],
                                                                                    "name": friend["name"], "first": friend["first"], "last": friend["last"]}))
        elif here and (not saved or saved["league"] != league):
            if not claim_slot(uni, friend, league, friend["team"]):
                continue
            out.append(("stamp", f"stamp:{friend['id']}:{league}:{friend['team']}", stamp_payload(friend, league)))
        elif here:
            diff = deltas(friend)
            if diff:
                payload = {"pid": friend["id"], "league": league, "team": friend["team"], "slot": saved["slot"],
                           "name": friend["name"], **{f"d_{k}": v for k, v in diff.items()}}
                out.append(("sync", f"sync:{friend['id']}:{_hash(diff)}", payload))
    return [Change(cid, kind, payload) for kind, cid, payload in out]


def finish_change(uni, change_kind, payload):
    friend = uni["players"].get(payload["pid"])
    if friend is None:
        return
    league = payload["league"]
    if change_kind == "stamp":
        friend["save"] = {"league": league, "team": payload["team"], "slot": payload["slot"], "synced": {
            "ratings": dict(payload["ratings"]), "potentials": dict(payload["potentials"]),
            "tendencies": dict(payload["tendencies"])}}
    elif change_kind == "sync":
        synced = friend["save"]["synced"]
        for part in ("ratings", "potentials", "tendencies"):
            for key, delta in payload.get(f"d_{part}", {}).items():
                synced[part][key] = synced[part].get(key, 0) + delta
    elif change_kind == "vacate":
        for slot in uni["slots"][league][payload["slot"]["team"]]:
            if slot["name"] == payload["slot"]["name"]:
                slot["claimed_by"] = None
        if friend.get("save") and friend["save"]["league"] == league:
            friend["save"] = None
