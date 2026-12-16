"""Feed to universe: what happened in the sim, filed under the friends it concerns by their save identity."""
from __future__ import annotations

from ..season import trust
from ..season.challenges import on_floor
from ..season.constants import POTENTIAL_OF
from ..season.util import identity
from .feed import last_day

HOT, COLD, MIN_GAMES_FOR_FORM = 1.4, 0.6, 3


def games_next(upcoming, legs):
    """{league: {team: games}} in the next sim, from fixtures the save already holds. Only for a phase the fixtures
    cover (preseason, regular season); playoff games are made a day at a time, so those leagues are left out."""
    out = {}
    for league, leg in (legs or {}).items():
        fixtures = (upcoming or {}).get(league) or {}
        if leg.get("phase") not in ("preseason", "regular") or not any(
                ph == leg["phase"] for games in fixtures.values() for _, ph in games):
            continue
        out[league] = {team: sum(1 for ahead, ph in games if ph == leg["phase"] and ahead <= leg["days"])
                       for team, games in fixtures.items()}
    return out


def line_text(line):
    return f"{line.get('pts', 0)} pts, {line.get('reb', 0)} reb, {line.get('ast', 0)} ast"


def career_of(friend):
    return friend.setdefault("career", {"games": 0, "pts": 0, "best_pts": 0, "reb": 0, "ast": 0, "milestones": []})


def update_form(friend, lines, sim_flags):
    career = career_of(friend)
    played = [l for l in lines if on_floor(l)]
    if career["games"] and played:
        sim_flags["career_high"] = career["best_pts"]
    form = []
    if played and career["games"] >= MIN_GAMES_FOR_FORM:
        average, mine = career["pts"] / career["games"], sum(l["pts"] for l in played) / len(played)
        form = ["hot_streak"] if mine >= HOT * average and mine >= 10 else ["slump"] if mine <= COLD * average else []
    if lines and lines[-1].get("win") is False:
        form.append("after_loss")
    return form


def book_career(friend, lines):
    career = career_of(friend)
    for line in lines:
        if not on_floor(line):
            continue
        career["games"] += 1
        career["pts"] += line.get("pts", 0)
        career["reb"] += line.get("reb", 0)
        career["ast"] += line.get("ast", 0)
        career["best_pts"] = max(career["best_pts"], line.get("pts", 0))
    friend["last_line"] = line_text(lines[-1]) if lines else friend.get("last_line", "")


def refresh_from_save(friend, saved):
    friend["ratings"].update(saved["ratings"])
    friend["potentials"].update({k: v for k, v in saved["potentials"].items() if k in POTENTIAL_OF.values()})
    friend["height"], friend["weight"] = saved.get("height", friend["height"]), saved.get("weight", friend["weight"])
    if friend.get("save"):
        synced = friend["save"]["synced"]
        synced["ratings"] = dict(saved["ratings"])
        synced["height"] = friend["height"]
        synced["potentials"] = {k: saved["potentials"].get(k, v) for k, v in synced["potentials"].items()}


def who(friend):
    save = friend["save"]
    return {"fid": str(save["fid"]), "name": save.get("name") or friend["name"], "dob": save.get("dob"), "team": save["team"]}


def ingest(uni, step, feed, results):
    friends = [p for _, p in sorted(uni["players"].items()) if p.get("friend") and p["status"] == "active"]
    sim = {"games": [], "top": {}, "flags": {}, "boxes": {}, "ctx": {}, "standings": {}, "awards": [], "news": [],
           "champion": {}, "playoff_wins": {}, "weekly": [], "notable": [], "highlights": [], "audit": []}
    for league in step.leagues:
        here = {p["id"]: who(p) for p in friends if identity(p) and p["save"]["league"] == league}
        data = feed.read(league, results[league], uni, here)
        sim["games"] += [dict(g, league=league) for g in data["games"]]
        sim["standings"][league] = data["standings"]
        for tid, row in data["standings"].items():
            uni["teams"][tid].update(wins=row["w"], losses=row["l"], streak=row.get("streak", ""))
        uni["last_day"][league] = max(last_day(uni, league), data["last_day"])
        uni.setdefault("last_day_season", {})[league] = uni["calendar"]["season"]
        everyone = [(l["pts"], n, l) for n, ls in data["box"].items() for l in ls if on_floor(l)]
        sim["top"][league] = [{"name": n, "fid": l.get("fid"), "team": l["team"], "pts": l["pts"], "line": line_text(l)}
                              for _, n, l in sorted(everyone, key=lambda t: -t[0])[:3]]
        sim["notable"] += [dict(l, name=n, league=league) for _, n, l in sorted(everyone, key=lambda t: -t[0])
                           if l["pts"] >= 30 or sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if l.get(k, 0) >= 10) >= 3][:10]
        sim["awards"] += data["awards"]
        sim["audit"] += [f"{league}: {a}" for a in data.get("audit", [])]
        seat = {(w["fid"], w["team"]): pid for pid, w in here.items()}
        sim["highlights"] += [dict(h, league=league, player_id=seat.get((str(h.get("fbpb_id")), h["team"])))
                              for h in data.get("highlights", [])]
        sim["news"] += data["news"]
        sim["weekly"] += data["weekly"]
        if data["champion"]:
            sim["champion"][league] = data["champion"]
        sim["playoff_wins"].update(data["playoff_wins"])
        if data.get("playoff_alive") is not None:
            sim.setdefault("playoff_alive", {})[league] = sorted(data["playoff_alive"])
        if data.get("upcoming"):
            sim.setdefault("upcoming", {})[league] = data["upcoming"]
        by_fid = {}
        for friend in friends:
            if friend["level"] != league:
                continue
            me = here.get(friend["id"])
            lines = [l for l in data["box_ids"].get(me["fid"], []) if l["team"] == me["team"]] if me else []
            flags = sim["flags"].setdefault(friend["id"], {})
            sim["ctx"][friend["id"]] = update_form(friend, lines, flags)
            sim["boxes"][friend["id"]] = lines
            sim.setdefault("peer_lines", {})[friend["id"]] = peer_lines(data["box"], lines)
            sim.setdefault("trust_peers", {})[friend["id"]] = trust.peer_sample(
                data["box"], lines, me["fid"] if me else None, me["team"] if me else None)
            book_career(friend, lines)
            if friend["id"] in data["ratings"]:
                refresh_from_save(friend, data["ratings"][friend["id"]])
            depth = data["depth_ids"].get(me["fid"]) if me else None
            totals = data.get("totals_ids", {}).get(me["fid"]) if me else None
            if totals and totals["team"] == me["team"]:
                sim.setdefault("totals", {})[friend["id"]] = totals
            if depth and depth["team"] == me["team"]:
                friend["depth"] = dict(depth, recent_games=recent_games(uni, lines))
                friend["role"] = depth["role"]
            if me:
                by_fid[me["fid"]] = friend
        for award in data["weekly"]:
            friend = by_fid.get(award.get("fid"))
            key = f"{award['award']}:{award['date']}:{award.get('fid')}"
            if friend and key not in uni["awards_seen"] and "week" in award["award"].lower():
                uni["awards_seen"].append(key)
                sim["flags"].setdefault(friend["id"], {})["player_of_week"] = True
    return sim


def peer_lines(box, lines, spread=5, limit=40):
    """Games by players who got about his minutes, for building quests before he has his own history."""
    played = [l.get("min", 0) for l in lines if on_floor(l)]
    mine = sum(played) / len(played) if played else 2
    near = [l for ls in box.values() for l in ls if on_floor(l) and abs(l.get("min", 0) - mine) <= spread]
    near.sort(key=lambda l: (abs(l.get("min", 0) - mine), -l.get("pts", 0)))
    return [{k: v for k, v in l.items() if isinstance(v, (int, float))} for l in near[:limit]]


def recent_games(uni, lines):
    out = []
    for line in reversed(lines[-5:]):
        opp = uni["teams"].get(line.get("opp")) or {}
        out.append({"result": "W" if line.get("win") else "L", "opp": opp.get("abbr") or line.get("opp", ""),
                    "day": line.get("day"), "line": line_text(line)})
    return out
