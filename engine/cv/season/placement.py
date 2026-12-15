from datetime import datetime, timedelta, timezone

from . import points
from .fans import college_extra
from .generate import overall
from .seats import SeatError, league_teams
from .tree import prestige_gain
from .util import rng_for

OFFER_COUNT = 3
POSITION_WANT = 3


def position_need(seats, tid, pos, leaving=()):
    same = sum(1 for p in seats.rosters[tid] if p["pos"] == pos and p["id"] not in leaving)
    return max(0, POSITION_WANT - same)


def fit_score(player, tid, uni, seats, rng, leaving=()):
    prestige = uni["teams"][tid].get("prestige", 50)
    ovr = overall(player)
    need = position_need(seats, tid, player["pos"], leaving) * 5
    return round(need + 0.1 * prestige - 0.15 * abs(prestige - ovr) + rng.gauss(0, 2), 3)


def departing_ids(uni, level, cfg):
    return {p["id"] for p in uni["players"].values()
            if p["status"] == "active" and p["level"] == level and is_senior(p, cfg)}


def is_senior(player, cfg):
    if player["level"] == "prep":
        return player["class_year"] >= 4 or player["age"] > cfg.prep_max_age
    if player["level"] == "college":
        return player["class_year"] >= 4 or player["age"] >= cfg.college_max_age
    return False


def make_college_offers(uni, cfg, seats):
    offers = uni.setdefault("offers", {})
    season = uni["calendar"]["season"]
    leaving = departing_ids(uni, "college", cfg)
    made = []
    for pid in sorted(uni["players"]):
        p = uni["players"][pid]
        if not (p["friend"] and p["status"] == "active" and p["level"] == "prep" and is_senior(p, cfg)):
            continue
        if offers.get(pid, {}).get("season") == season:
            continue
        rng = rng_for(cfg.seed, "offers", season, pid)
        scored = sorted(((fit_score(p, tid, uni, seats, rng, leaving), tid)
                         for tid in league_teams(uni, "college")), reverse=True)
        offers[pid] = {"season": season, "pick": None,
                       "options": [{"team": tid, "score": s} for s, tid in scored[:OFFER_COUNT + college_extra(uni, p)]]}
        made.append(pid)
    return made


def promote(uni, player, new_level, tid, cfg):
    old = player["level"]
    season = uni["calendar"]["season"]
    if player["friend"] and cfg.tree is not None and old in ("prep", "college"):
        claimed = player.setdefault("prestige_claimed", [])
        if old not in claimed:
            claimed.append(old)
            gain = prestige_gain(player, cfg.tree, old)
            if gain:
                points.post(uni, [points.make_entry(f"offseason-{season}", player["id"], f"prestige:{old}", gain)])
    if player["friend"]:
        player["respec_until"] = respec_deadline(uni, cfg)
    player["history"].append({"season": uni["calendar"]["season"], "event": "moved",
                              "from": old, "to": new_level, "team": tid})
    player["class_year"] = 1
    player["moved_season"] = uni["calendar"]["season"]


def respec_deadline(uni, cfg):
    now = datetime.fromisoformat(uni["now"]) if uni.get("now") else datetime(2000, 1, 1, tzinfo=timezone.utc)
    return (now + timedelta(days=cfg.respec_days)).isoformat(timespec="seconds")


def friend_destination(uni, player, cfg, seats, rng):
    offer = uni.get("offers", {}).get(player["id"])
    options = [o["team"] for o in offer["options"]] if offer else []
    pick = offer.get("pick") if offer else None
    ordered = ([pick] if pick in options else []) + [t for t in options if t != pick]
    for tid in ordered:
        if seats.friends_on(tid) < cfg.spare_target and seats.has_real_seat(tid):
            return tid
    return best_open_team(uni, player, "college", seats, rng)


def best_open_team(uni, player, league, seats, rng):
    teams = [t for t in league_teams(uni, league) if seats.has_real_seat(t)]
    if not teams:
        raise SeatError(f"no {league} team has a free reserve seat for {player['name']} ({player['id']})")
    return max(teams, key=lambda t: (fit_score(player, t, uni, seats, rng), t))


def place_prep_grads(uni, cfg, seats):
    season = uni["calendar"]["season"]
    seniors = sorted((p for p in uni["players"].values()
                      if p["status"] == "active" and p["level"] == "prep" and is_senior(p, cfg)),
                     key=lambda p: (not p["friend"], -overall(p), p["id"]))
    placed, unplaced_ai = [], []
    for p in seniors:
        rng = rng_for(cfg.seed, "place", season, p["id"])
        if p["friend"]:
            tid = friend_destination(uni, p, cfg, seats, rng)
            seats.room_for_friend(tid)
        else:
            open_teams = [t for t in league_teams(uni, "college") if seats.free_for_ai(t) > 0]
            if not open_teams:
                seats.release(p, "fa")
                p["status"] = "ended"
                unplaced_ai.append(p["id"])
                continue
            tid = max(open_teams, key=lambda t: (fit_score(p, t, uni, seats, rng), t))
        promote(uni, p, "college", tid, cfg)
        seats.place(p, tid)
        placed.append(p["id"])
    return {"placed": placed, "ai_unplaced": unplaced_ai}
