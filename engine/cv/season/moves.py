"""Transfer, portal and trade requests: a friend buried on the bench asks out, and the offseason moves him if a
team has a real seat and a path to minutes. A roster spot, never a minutes promise. Off unless moves_enabled."""
from __future__ import annotations

from types import SimpleNamespace

from ..zengm.mapping import sim_ratings
from .contracts import CAP, MIN_SALARY, payroll, salary_in
from . import fans as fans_mod
from .placement import departing_ids, fit_score, is_senior
from .roles import ROTATION_MPG
from .seats import Seats, league_teams, season_of
from .stories import full_name
from .util import clamp, identity, rng_for, stable_hash

BURIED_RANK = 9
NEED_SIMS = 3
FAN_COST, MOOD_COST = 30, 3
TOP_SPOTS, MIN_GAIN, GAIN_SCORE = 7, 2, 3
FRIEND_CAP = 3
PROTECT = 8
TRADE_ODDS = 0.6
OFFERS = 3
SIMILAR_PAY = 0.25
KIND = {"prep": "transfer", "college": "portal", "pro": "trade"}
OPEN = ("open", "offered")
AGE_LIMITS = SimpleNamespace(prep_max_age=17, college_max_age=22)


def enabled(uni):
    return bool(uni.get("moves_enabled"))


def _emit(uni, event_id, type, **payload):
    if all(e["id"] != event_id for e in uni.setdefault("events", [])):
        uni["events"].append({"id": event_id, "type": type, "payload": payload})


def _team(uni, tid):
    team = uni["teams"].get(tid) or {}
    return {"name": full_name(team) or tid or "", "abbr": team.get("abbr", tid), "color": team.get("color", "")}


def _news(uni, key, kind, pid, headline, **values):
    news = uni.setdefault("news", [])
    if all(n["key"] != key for n in news):
        news.append({"key": key, "kind": kind, "headline": headline, "player_id": pid, "values": values})


def dress(p):
    """ZenGM dresses and plays guys in this order, so it is the honest depth chart."""
    r = sim_ratings(p)
    return sum(r.values()) / len(r)


def depth_rank(player, roster, leaving=()):
    mine = dress(player)
    return 1 + sum(1 for p in roster if p["id"] != player["id"] and p["id"] not in leaving and dress(p) > mine)


def pushes_out_friend(player, roster, leaving=()):
    """Rule 3: nobody's guy who is in the top 8 now drops to 9th or lower because this one shows up."""
    kept = [p for p in roster if p["id"] not in leaving and p["id"] != player["id"]]
    return any(f.get("friend") and depth_rank(f, kept) <= PROTECT < depth_rank(f, kept + [player]) for f in kept)


def friends_on(roster, but=None):
    return sorted(p["name"] for p in roster if p.get("friend") and p["id"] != but)


def pay(p, season):
    return salary_in(p, season + 1) or salary_in(p, season)


def cap_ok(before, after, season):
    return payroll(after, season + 1) <= max(CAP, payroll(before, season + 1))


def trade_partner(uni, cfg, player, tid, seats):
    """One AI player comes back: no better than him, similar money, both teams still legal under the cap."""
    season, mine, here = season_of(uni), dress(player), player["team"]
    want = pay(player, season)
    pool = [p for p in seats.rosters[tid] if not p.get("friend") and dress(p) <= mine]
    if cfg.contracts:
        near = max(want * SIMILAR_PAY, 2 * MIN_SALARY)
        pool = [p for p in pool if pay(p, season) and abs(pay(p, season) - want) <= near]
        theirs, ours = seats.rosters[tid], seats.rosters[here]
        pool = [p for p in pool
                if cap_ok(theirs, [x for x in theirs if x is not p] + [player], season)
                and cap_ok(ours, [x for x in ours if x is not player] + [p], season)]
    key = (lambda p: (abs(pay(p, season) - want), -dress(p), p["id"])) if cfg.contracts else (lambda p: (-dress(p), p["id"]))
    return min(pool, key=key, default=None)


def open_seat(seats, tid, taken):
    return tid not in taken and seats.has_real_seat(tid) and seats.friends_on(tid) < FRIEND_CAP


def candidates(uni, cfg, player, seats, leaving=(), taken=()):
    """Teams at his level where he would land top 7 and at least 2 spots better than now, without burying a friend."""
    here = player["team"]
    now = depth_rank(player, seats.rosters[here], leaving)
    out = []
    for tid in league_teams(uni, player["level"]):
        if tid == here or not open_seat(seats, tid, taken):
            continue
        roster = seats.rosters[tid]
        there = depth_rank(player, roster, leaving)
        if there > TOP_SPOTS or there > now - MIN_GAIN or pushes_out_friend(player, roster, leaving):
            continue
        if player["level"] == "pro" and trade_partner(uni, cfg, player, tid, seats) is None:
            continue
        out.append((tid, now, there))
    return out


def fresh_watch(season, team):
    return {"season": season, "team": team, "buried": 0, "need": NEED_SIMS, "last": [], "rank": None, "mpg": None,
            "eligible": False}


def request_of(uni, pid, season=None):
    req = uni.get("move_requests", {}).get(pid)
    return req if req and (season is None or req["season"] == season) else None


def can_ask(uni, p, cfg=None):
    cfg = cfg or AGE_LIMITS
    w = p.get("move_watch") or {}
    if p.get("status") != "active" or p.get("level") not in KIND or request_of(uni, p["id"], season_of(uni)):
        return False
    if p["level"] != "pro" and (is_senior(p, cfg) or p["level"] in p.get("moved_levels", [])):
        return False
    if p["level"] == "college" and p.get("declare_early"):
        return False
    return w.get("buried", 0) >= NEED_SIMS and (w.get("rank") or 0) >= BURIED_RANK


def sim_phase(sim, level):
    return (sim.get("league_phases") or {}).get(level) or (sim.get("sim_id", "").split("-") + ["", ""])[1]


def is_his(values, p, uni):
    """Seat id and league when the news has them. Older news had only a name, so his team must match too."""
    if values.get("fid"):
        return identity(p) == (values.get("league"), str(values["fid"]))
    team = full_name((uni.get("teams") or {}).get(p.get("team")))
    names = {p["name"], (p.get("save") or {}).get("name")}
    return bool(team) and values.get("team") == team and values.get("name") in names


def step_watch(uni, sim, boxes, cfg=None):
    """Counts healthy regular-season sims under 14 mpg with his current team. Injured sims do not count."""
    if not enabled(uni):
        return {}
    season = season_of(uni)
    hurt = [n.get("values") or {} for n in sim.get("news", []) if n.get("kind") == "injury"]
    eligible = []
    for pid, p in sorted(uni["players"].items()):
        if not p.get("friend") or p.get("status") != "active":
            continue
        w = p.get("move_watch")
        if not w or w.get("season") != season or w.get("team") != p.get("team"):
            w = p["move_watch"] = fresh_watch(season, p.get("team"))
        lines = boxes.get(pid, [])
        if sim_phase(sim, p["level"]) == "regular" and lines and not any(is_his(v, p, uni) for v in hurt):
            mpg = round(sum(l.get("min", 0) for l in lines) / len(lines), 1)
            w["last"] = (w["last"] + [mpg])[-NEED_SIMS:]
            w["buried"] = min(NEED_SIMS, w["buried"] + 1) if mpg < ROTATION_MPG else 0
        depth = p.get("depth") or {}
        w["rank"], w["mpg"] = depth.get("minutes_rank"), depth.get("mpg")
        w["eligible"] = can_ask(uni, p, cfg)
        if w["eligible"]:
            eligible.append(pid)
    return {"eligible": eligible}


def sync_requests(uni, rows):
    """Requests the site filed. The fans came off in the database; the engine owns mood, so it takes the 3 here, once."""
    book = uni.setdefault("move_requests", {})
    friends = {p["db_id"]: p for p in uni["players"].values() if p.get("friend") and p.get("db_id")}
    for row in sorted(rows, key=lambda r: r["id"]):
        p = friends.get(row["player_id"])
        if p is None:
            continue
        req = book.get(p["id"])
        if req is None or req["db_id"] != row["id"]:
            req = book[p["id"]] = {"db_id": row["id"], "season": row["season"], "level": row["level"],
                                   "kind": row["kind"], "status": "open", "from": p.get("team"), "offers": [],
                                   "pick": None, "ranks": [], "pushed": "open"}
            p["morale"] = int(clamp(p.get("morale", 50) - MOOD_COST, 0, 100))
            if p.get("move_watch"):
                p["move_watch"]["eligible"] = False
            _emit(uni, f"move_request:{row['season']}:{p['id']}", "move_request", player_id=p["id"], name=p["name"],
                  kind=req["kind"], level=req["level"], team=_team(uni, p.get("team")), season=row["season"])
        if row.get("status") == "withdrawn" and req["status"] in OPEN:
            req["status"] = req["pushed"] = "withdrawn"
        req["pick"] = row.get("pick")
        req["ranks"] = [t for t in (row.get("prefs") or []) if isinstance(t, str)][:OFFERS]
    return book


def _deny(uni, pid, req, reason):
    req.update(status="stayed", result={"reason": reason})
    p = uni["players"][pid]
    _emit(uni, f"move_denied:{req['season']}:{pid}", "move_denied", player_id=pid, name=p["name"], kind=req["kind"],
          reason=reason, team=_team(uni, p.get("team")), season=req["season"])


def make_offers(uni, cfg, leagues):
    """After his league's playoffs: up to 3 teams with a path to minutes. Pro offers are the interested teams."""
    if not enabled(uni):
        return []
    season = season_of(uni)
    window = uni.setdefault("move_offer_leagues", {})
    done = window[str(season)] = sorted(set(window.get(str(season), [])) | set(leagues))
    seats, made = Seats(uni, cfg), []
    for pid, req in sorted(uni.get("move_requests", {}).items()):
        if req["season"] != season or req["status"] != "open" or req["level"] not in done:
            continue
        p = uni["players"].get(pid)
        if not p or p.get("status") != "active" or p.get("level") != req["level"]:
            _deny(uni, pid, req, "moved_on")
            continue
        leaving = departing_ids(uni, p["level"], cfg) - {pid} if p["level"] != "pro" else set()
        rng = rng_for(cfg.seed, "move_offers", season, pid)
        options = []
        for tid, now, there in candidates(uni, cfg, p, seats, leaving):
            score = round(fit_score(p, tid, uni, seats, rng, leaving) + GAIN_SCORE * (now - there), 3)
            options.append({"team": tid, "score": score, "now": now, "would_be": there,
                            "friends": friends_on(seats.rosters[tid], pid)})
        options.sort(key=lambda o: (-o["score"], o["team"]))
        req["offers"] = options[:OFFERS]
        if not req["offers"]:
            _deny(uni, pid, req, "no_offers")
            continue
        req["status"] = "offered"
        made.append(pid)
        _emit(uni, f"transfer_offers:{season}:{pid}", "transfer_offers", player_id=pid, name=p["name"],
              kind=req["kind"], count=len(req["offers"]), team=_team(uni, p["team"]), season=season,
              teams=[_team(uni, o["team"])["name"] for o in req["offers"]])
    return made


def clash_order(uni, cfg, pids, season):
    """Rule 2 and 8: the more buried guy goes first, then a seeded draw. Never first come, first served."""
    def key(pid):
        w = uni["players"][pid].get("move_watch") or {}
        mpg = w.get("mpg")
        return (99 if mpg is None else mpg, -(w.get("rank") or 0), stable_hash([cfg.seed, "clash", season, pid]))
    return sorted(pids, key=key)


def incoming(uni, season):
    return uni.setdefault("move_incoming", {}).setdefault(str(season), [])


def _waiting(uni, season, levels):
    """Offered requests at these levels. One filed too late for offers stays, and the cost stands."""
    book = uni.get("move_requests", {})
    for pid, req in sorted(book.items()):
        if req["season"] == season and req["status"] == "open" and req["level"] in levels:
            _deny(uni, pid, req, "too_late")
    return [pid for pid, req in sorted(book.items())
            if req["season"] == season and req["status"] == "offered" and req["level"] in levels]


def _settle(uni, p, req, old, tid, season, kind, **extra):
    if fans_mod.enabled(uni):
        fans_mod.on_team_change(p)
    p.setdefault("history", []).append({"season": season, "event": kind, "from": old, "team": tid})
    if p["level"] != "pro":
        p.setdefault("moved_levels", []).append(p["level"])
    p["move_watch"] = fresh_watch(season, tid)
    offer = next((o for o in req["offers"] if o["team"] == tid), {})
    req.update(status="moved", result={"from": old, "to": tid, "would_be": offer.get("would_be"), **extra})
    incoming(uni, season).append(tid)
    new, was = _team(uni, tid), _team(uni, old)
    _emit(uni, f"{kind}:{season}:{p['id']}", kind, player_id=p["id"], name=p["name"], team=new, from_team=was,
          season=season, level=p["level"], would_be=offer.get("would_be"), **extra)
    return new["name"], was["name"]


def step_transfers(uni, cfg):
    """Prep family moves and college portal moves, after the freshmen have their seats. No pick means he stays."""
    if not enabled(uni):
        return {}
    season, seats = season_of(uni), Seats(uni, cfg)
    taken, moved, stayed = incoming(uni, season), [], []
    for pid in clash_order(uni, cfg, _waiting(uni, season, ("prep", "college")), season):
        req, p = uni["move_requests"][pid], uni["players"][pid]
        if p.get("status") != "active" or p["level"] != req["level"] or p.get("team") != req["from"]:
            _deny(uni, pid, req, "moved_on")
            stayed.append(pid)
            continue
        picks = [o["team"] for o in req["offers"]]
        order = [req["pick"]] + [t for t in picks if t != req["pick"]] if req.get("pick") in picks else []
        tid = next((t for t in order if open_seat(seats, t, taken) and not pushes_out_friend(p, seats.rosters[t])), None)
        if tid is None:
            _deny(uni, pid, req, "no_pick" if not order else "no_seat")
            stayed.append(pid)
            continue
        old = p["team"]
        seats.room_for_friend(tid)
        seats.place(p, tid)
        new, was = _settle(uni, p, req, old, tid, season, "transfer")
        line = f"{p['name']} transfers to {new}." if p["level"] == "prep" else f"{p['name']} leaves {was} through the portal and lands at {new}."
        _news(uni, f"move:{season}:{pid}", "transfer", pid, line + " The minutes are his to earn.", name=p["name"],
              old_team=was, new_team=new, pos=p.get("pos", ""))
        moved.append(pid)
    return {"moved": moved, "stayed": stayed}


def step_trades(uni, cfg):
    """One seeded 60% roll per open pro request. His ranked teams first, then the AI picks among the rest."""
    if not enabled(uni):
        return {}
    season, seats = season_of(uni), Seats(uni, cfg)
    taken, traded, stayed = incoming(uni, season), [], []
    for pid in clash_order(uni, cfg, _waiting(uni, season, ("pro",)), season):
        req, p = uni["move_requests"][pid], uni["players"][pid]
        if p.get("status") != "active" or p["level"] != "pro" or p.get("team") != req["from"]:
            _deny(uni, pid, req, "moved_on")
            stayed.append(pid)
            continue
        if rng_for(cfg.seed, "trade", season, pid).random() >= TRADE_ODDS:
            _deny(uni, pid, req, "no_deal")
            stayed.append(pid)
            continue
        offered = [o["team"] for o in req["offers"]]
        order = [t for t in req.get("ranks", []) if t in offered] + [t for t in offered if t not in req.get("ranks", [])]
        deal = None
        for tid in order:
            if not open_seat(seats, tid, taken) or pushes_out_friend(p, seats.rosters[tid]):
                continue
            partner = trade_partner(uni, cfg, p, tid, seats)
            if partner is not None:
                deal = (tid, partner)
                break
        if deal is None:
            _deny(uni, pid, req, "no_fit")
            stayed.append(pid)
            continue
        tid, partner = deal
        old = p["team"]
        seats.place(p, tid)
        seats.place(partner, old)
        partner.setdefault("history", []).append({"season": season, "event": "traded", "from": tid, "team": old})
        new, was = _settle(uni, p, req, old, tid, season, "trade", partner=partner["name"])
        _news(uni, f"move:{season}:{pid}", "trade", pid, f"The {was} trade {p['name']} to the {new} for {partner['name']}."
              " He asked for a fresh start. He still has to earn the minutes.", name=p["name"], old_team=was,
              new_team=new, pos=p.get("pos", ""))
        traded.append(pid)
    return {"traded": traded, "stayed": stayed}
