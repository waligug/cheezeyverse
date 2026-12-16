"""Friends: the characters people made on the site, their reserve seats and what the saves still need."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from functools import lru_cache

from ..config import REPO
from ..runner.protocols import Change
from ..store.rows import friend_from_row, friend_id, sync_from_row
from ..season.constants import POTENTIAL_OF, RATING_MAX
from ..season import moves
from ..season.generate import curve, overall
from ..season.seats import league_teams
from ..season.util import rng_for
from .savenames import ascii_name

SLOT_KEYS = ("fid", "name", "first", "last", "dob", "height", "weight")
BOOST_REASON = "Freshman catch-up: starts at the average for his age"
STATES = {
    "AL": (32.8, -86.8), "AK": (64.7, -152.0), "AZ": (34.3, -111.7), "AR": (34.9, -92.4), "CA": (37.2, -119.5),
    "CO": (39.0, -105.5), "CT": (41.6, -72.7), "DE": (39.0, -75.5), "DC": (38.9, -77.0), "FL": (28.6, -82.4),
    "GA": (32.7, -83.4), "HI": (20.3, -156.4), "ID": (44.4, -114.6), "IL": (40.0, -89.2), "IN": (39.9, -86.3),
    "IA": (42.1, -93.5), "KS": (38.5, -98.4), "KY": (37.5, -85.3), "LA": (31.1, -92.0), "ME": (45.4, -69.2),
    "MD": (39.0, -76.8), "MA": (42.3, -71.8), "MI": (44.3, -85.4), "MN": (46.3, -94.3), "MS": (32.7, -89.7),
    "MO": (38.4, -92.5), "MT": (47.0, -109.6), "NE": (41.5, -99.8), "NV": (39.3, -116.6), "NH": (43.7, -71.6),
    "NJ": (40.2, -74.7), "NM": (34.4, -106.1), "NY": (42.9, -75.5), "NC": (35.6, -79.4), "ND": (47.5, -100.5),
    "OH": (40.3, -82.8), "OK": (35.6, -97.5), "OR": (43.9, -120.6), "PA": (40.9, -77.8), "RI": (41.7, -71.6),
    "SC": (33.9, -80.9), "SD": (44.4, -100.2), "TN": (35.9, -86.4), "TX": (31.5, -99.3), "UT": (39.3, -111.7),
    "VT": (44.1, -72.7), "VA": (37.5, -78.9), "WA": (47.4, -120.5), "WV": (38.6, -80.6), "WI": (44.6, -89.9),
    "WY": (43.0, -107.6), "PR": (18.2, -66.5),
}
REGIONS = {"AB": (54.5, -115.0), "SK": (54.0, -106.0), "MB": (54.0, -97.5), "QC": (47.0, -71.5), "ISR": (31.4, 35.0),
           "ENG": (52.6, -1.5), "FRA": (46.6, 2.4), "GER": (51.1, 10.4), "ITA": (42.8, 12.6), "NLD": (52.2, 5.5)}
CITIES = {"SAS": (52.13, -106.67), "WET": (52.97, -113.37), "PIE": (44.37, -100.35), "LIN": (40.81, -96.70),
          "MTL": (45.50, -73.57), "ALB": (42.65, -73.76), "QUA": (41.82, -71.41), "REN": (39.62, -82.08),
          "LOU": (38.25, -85.76), "MEM": (35.15, -90.05), "LIT": (34.75, -92.29), "JAC": (32.30, -90.18),
          "DAL": (32.78, -96.80), "JER": (31.77, 35.21), "ARI": (32.10, 35.17), "FLE": (40.68, -102.84)}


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


def pull_friends(hub, sim_db_id=None, weeks=None):
    """Reads every live friend, with the week saved for sim_db_id (the claimed sim; the current one if not given).
    weeks, when given, is the copy read at the claim and the database is not asked again."""
    uni, gateway = hub.uni, hub.gateway
    if sim_db_id is None:
        sim_db_id = (uni["db"].get("current") or {}).get("id")
    if weeks is None:
        weeks = gateway.week(sim_db_id) if sim_db_id is not None else {}
    deals = {d["db_id"]: d for d in uni["deals"].values() if d.get("db_id")}
    for row in gateway.live_players():
        pid = friend_id(row["id"])
        friend = uni["players"].get(pid)
        if friend is None:
            friend = uni["players"][pid] = friend_from_row(row, hub.seed)
        sync_from_row(friend, row, weeks.get(row["id"]), claimed_sim=sim_db_id)
        if "hometown" in row:
            friend["hometown"] = row["hometown"]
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
    uni["moves_enabled"] = moves_on(hub)
    if uni["moves_enabled"]:
        moves.sync_requests(uni, gateway.move_requests(uni["calendar"]["season"]))
    seed = getattr(hub, "seed", "cv")
    if getattr(hub.config, "engine", "") == "zengm":
        from ..zengm.game import ensure_seats  # seats must exist before anyone is seated in one
        for league in ("prep", "college", "pro"):
            ensure_seats(hub, league)
        waiting = place_new_friends(uni, seed=seed)
        while waiting and ensure_seats(hub, "prep"):
            waiting = place_new_friends(uni, seed=seed)
    else:
        waiting = place_new_friends(uni, seed=seed)
    for friend in waiting:
        alert(hub, f"unplaced:{friend['id']}", friend, "every prep team is out of reserve seats, so "
              f"{friend['name']} is still waiting for a team")
    repair_start_boosts(uni)
    if getattr(hub.config, "engine", "") == "zengm":
        seed_workload(hub)
    hub.pulled = True


def moves_on(hub):
    """Transfer requests need the reseat, which only ZenGM can do, and the owner's moves_enabled switch."""
    settings = getattr(hub.gateway, "settings", None)
    if getattr(hub.config, "engine", "") != "zengm" or settings is None:
        return False
    return settings().get("moves_enabled") in (True, "true")


def random_team(teams, friend, seed="cv"):
    """Any team with an open seat, the same one every time for the same friend."""
    return rng_for(seed, "new-friend-team", friend["id"]).choice(sorted(t["id"] for t in teams))


@lru_cache(maxsize=None)
def team_regions(path=REPO / "universe" / "teams.csv"):
    with open(path, encoding="utf-8", newline="") as handle:
        return {r["abbrev"]: r["state"] for r in csv.DictReader(handle)}


def team_spot(tid):
    return CITIES.get(tid) or STATES.get(team_regions().get(tid)) or REGIONS.get(team_regions().get(tid))


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def nearest_team(teams, friend, seed="cv"):
    """The open team nearest his home state (ties drawn at random); random_team without a known hometown."""
    home = STATES.get(str(friend.get("hometown") or "").strip().upper())
    far = {t["id"]: round(km(home, team_spot(t["id"]))) for t in teams if home and team_spot(t["id"])}
    if not far:
        return random_team(teams, friend, seed)
    best = min(far.values())
    return rng_for(seed, "new-friend-team", friend["id"]).choice(sorted(t for t, d in far.items() if d == best))


def place_new_friends(uni, picker=None, seed="cv"):
    """Seats each pending friend in prep and gives him his starting boost. picker(teams, friend) gets the team
    records with an open seat and returns a team id; the default is nearest_team."""
    picker = picker or (lambda teams, friend: nearest_team(teams, friend, seed))
    waiting = []
    for friend in friends_of(uni, status="pending"):
        if friend.get("slot"):
            continue
        teams = [uni["teams"][t] for t in league_teams(uni, "prep") if seats_on(uni, "prep", t)]
        tid = picker(teams, friend) if teams else None
        if tid and claim_slot(uni, friend, "prep", tid):
            friend["status"], friend["level"], friend["team"] = "active", "prep", tid
            start_boost(uni, friend)
        else:
            waiting.append(friend)
    return waiting


def age_average(uni, level, age):
    peers = [overall(p) for p in uni["players"].values()
             if not p.get("friend") and p.get("status") == "active" and p.get("level") == level and p.get("age") == age]
    return sum(peers) / len(peers) if peers else curve(level, age)


def start_boost(uni, friend):
    """Lifts a new friend's ratings so his overall lands on the AI average for his age in his league. The points go
    to every rating in proportion to what he already has, so his build keeps its shape; height is not a rating.
    Matching potentials rise by the same amount. Runs once per friend (start_boost_applied)."""
    if friend.get("start_boost_applied"):
        return None
    friend["start_boost_applied"] = True
    ratings = friend.get("ratings")
    if not ratings:
        return None
    before = overall(friend)
    points = round((age_average(uni, friend.get("level", "prep"), friend.get("age", 14)) - before) * len(ratings))
    if points <= 0:
        return None
    total = sum(max(1, v) for v in ratings.values())
    shares = {k: points * max(1, v) / total for k, v in ratings.items()}
    add = {k: int(x) for k, x in shares.items()}
    for k in sorted(shares, key=lambda k: (-(shares[k] - add[k]), k))[:points - sum(add.values())]:
        add[k] += 1
    for k, n in add.items():
        ratings[k] = min(RATING_MAX, ratings[k] + n)
        pot = POTENTIAL_OF.get(k)
        if pot and pot in friend.get("potentials", {}):
            friend["potentials"][pot] = min(RATING_MAX, friend["potentials"][pot] + n)
    friend["start_boost"] = {"overall": round(overall(friend) - before, 1), "reason": BOOST_REASON}
    return friend["start_boost"]


def repair_start_boosts(uni):
    """One-time forward repair: friends seated before the starting boost existed get it now, once."""
    return {f["id"]: start_boost(uni, f) for f in friends_of(uni, status="active") if not f.get("start_boost_applied")}


def season_lines(world, fid, team, upto):
    """His regular-season box lines (seat id `fid` on `team`) on game days up to `upto`."""
    phase = {str(g["gid"]): (g["phase"], g["day"]) for g in world.get("schedule", [])}
    out = []
    for gid, box in world.get("boxes", {}).items():
        kind, day = phase.get(gid, ("", 0))
        if kind != "regular" or day > upto:
            continue
        out += [p["line"] for side in box["teams"] if side["tid"] == team for p in side["players"] if str(p["sid"]) == fid]
    return out


def seed_workload(hub):
    """One-time forward repair: this season's games played and started, from the ZenGM box scores already read, for
    friends who have no workload yet. postsim.track_workload adds every game read after this."""
    from ..zengm import world as wd
    from .feed import last_day
    uni = hub.uni
    season, worlds, seeded = (uni.get("calendar") or {}).get("season"), {}, {}
    if season is None:
        return seeded
    for f in friends_of(uni, status="active"):
        if f.get("workload", {}).get(str(season)) is not None:
            continue
        work = {"gp": 0, "gs": 0}
        save = f.get("save") or {}
        if save.get("fid") is not None and save.get("league"):
            key = save["league"]
            if key not in worlds:
                worlds[key] = wd.load(hub.config.save_dir(key))
            world = worlds[key]
            if world and world.get("season") == season:
                played = [l for l in season_lines(world, str(save["fid"]), f.get("team"), last_day(uni, key))
                          if l.get("played", l.get("min", 0) > 0)]
                work = {"gp": len(played), "gs": sum(1 for l in played if l.get("gs"))}
        f.setdefault("workload", {})[str(season)] = seeded[f["id"]] = work
    return seeded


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
        elif here and saved.get("team") != friend["team"] and uni.get("moves_enabled"):
            if not claim_slot(uni, friend, league, friend["team"]):
                problems.append((friend, f"{friend['name']} has no reserve seat on {friend['team']} ({league}); "
                                         "he stays where he is until one opens"))
                continue
            out.append(("stamp", f"reseat:{friend['id']}:{league}:{friend['team']}", stamp_payload(uni, friend, league)))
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
        elif old and old.get("team") != payload["team"]:
            for slot in uni["slots"].get(league, {}).get(old["team"], []):
                if slot["claimed_by"] == friend["id"]:
                    slot["claimed_by"] = None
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
