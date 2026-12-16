"""Calendar moments: college offers and boards, awards after the playoffs, the offseason."""
from __future__ import annotations

from ..season import progression as prog
from ..season import stories
from ..season.generate import board_score, overall, potential_overall
from ..season.postsim import emit
from ..season.seats import season_of
from ..season.util import identity, rng_for

GRADES = ("A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D")
STRENGTH_NOTE = {"3pShot": "Pure shooter.", "JumpShot": "Smooth jumper.", "Handling": "Ball on a string.",
                 "Passing": "Reads the floor well.", "InsideScoring": "Finishes through contact.",
                 "PerimeterDefense": "Locks up on the wing.", "PostDefense": "Holds his ground inside.",
                 "Blocking": "Swats everything.", "OReb": "Lives on the offensive glass.", "DReb": "Cleans the glass.",
                 "Stealing": "Quick hands.", "Quickness": "First step is gone.", "Jumping": "Plays above the rim.",
                 "Strength": "Big body.", "Stamina": "Runs all day.", "FtShot": "Money at the line."}


def team_card(uni, tid):
    team = uni["teams"].get(tid) or {}
    return {"name": stories.full_name(team), "abbr": team.get("abbr", tid), "color": team.get("color", "")}


def board_for(uni, cfg, level, limit=60):
    players = [p for p in uni["players"].values() if p["status"] == "active" and p["level"] == level
               and (prog.placement.is_senior(p, cfg) or (level == "college" and p["class_year"] >= 2))]
    ranked = sorted(players, key=lambda p: (-board_score(p), p["id"]))[:limit]
    out = []
    for rank, p in enumerate(ranked, 1):
        best = max(p["ratings"], key=lambda k: p["ratings"][k])
        out.append({"rank": rank, "player_id": p["id"] if p["friend"] else None, "name": p["name"], "pos": p["pos"],
                    "height": p.get("height"), "weight": p.get("weight"), "from": p["team"],
                    "grade": GRADES[min(len(GRADES) - 1, rank * len(GRADES) // (limit + 1))],
                    "note": STRENGTH_NOTE.get(best, ""), "ovr": overall(p), "pot": potential_overall(p)})
    return out


def finish_regular(uni, cfg, hub):
    season = str(season_of(uni))
    prog.prepare_offers(uni, cfg, hub.save)
    state = uni.setdefault("draft_state", {}).setdefault(season, {})
    state["board"] = {"prep": board_for(uni, cfg, "prep"), "college": board_for(uni, cfg, "college")}
    state["status"] = "open"


def finish_playoffs(uni, sim, leagues=None):
    """Leagues finish their playoffs on different sims; each one files its own awards and playoff wins."""
    season = str(season_of(uni))
    fresh = [a for a in sim["awards"] if a.get("group") != "staff" and (leagues is None or a.get("league") in leagues)]
    kept = [a for a in uni.get("season_awards", {}).get(season, []) if leagues is not None and a.get("league") not in leagues]
    uni.setdefault("season_awards", {})[season] = kept + fresh
    wins = uni.setdefault("playoff_wins", {}).setdefault(season, {})
    wins.update({t: n for t, n in sim["playoff_wins"].items() if leagues is None or uni["teams"].get(t, {}).get("league") in leagues})
    for award in fresh:
        friend = next((p for p in uni["players"].values() if p.get("friend") and identity(p)
                       and identity(p) == (award.get("league"), str(award.get("fid")))), None)
        if friend:
            emit(uni, f"{season}:award:{friend['id']}:{award['award']}", "award", award=award["award"],
                 player_id=friend["id"], name=friend["name"], team=team_card(uni, friend["team"]), season=int(season),
                 league=award["league"])


def snapshot_schools(uni):
    if uni.get("offseason_done") == season_of(uni):
        return
    run = (uni.get("journal") or {}).get(f"offseason:{season_of(uni)}") or {}
    if any((rec or {}).get("status") == "done" for rec in run.values()):
        return  # a resumed offseason: players already moved, keep the first snapshot
    uni.setdefault("schools", {}).update({p["id"]: p["team"] for p in uni["players"].values()
                                          if p["status"] == "active" and p["level"] in ("prep", "college")})


def signing_class(uni, season):
    moved = [p for p in uni["players"].values() if p.get("history") and p["history"][-1].get("season") == season
             and p["history"][-1].get("from") == "prep" and p["history"][-1].get("to") == "college"]
    return sorted(moved, key=lambda p: (-board_score(p), p["id"]))


def run_offseason(uni, cfg, hub):
    season = season_of(uni)
    snapshot_schools(uni)
    result = prog.run_offseason(uni, cfg, hub.save)
    state = uni.setdefault("draft_state", {}).setdefault(str(season), {})
    picks = uni.get("draft", {}).get(str(season), [])
    state.update(status="done", picks=picks, signing=[p["id"] for p in signing_class(uni, season)],
                 schools={pid: uni["schools"].get(pid) for pid in [p["player"] for p in picks]})
    announce_offseason(uni, season, state)
    return result


def announce_offseason(uni, season, state):
    klass = signing_class(uni, season)
    emit(uni, f"{season}:signing_day_start", "signing_day_start", season=season, count=len(klass))
    for rank, p in enumerate(klass, 1):
        if not p["friend"] and rank > 10:
            break
        team = team_card(uni, p["team"])
        prep = uni.get("schools", {}).get(p["id"])
        emit(uni, f"{season}:signing:{p['id']}", "signing", player_id=p["id"], name=p["name"], school=team["name"],
             team=team, from_team=team_card(uni, prep)["name"] if prep in uni["teams"] else None, pos=p["pos"],
             team_color=team["color"], rank=rank)
    picks = uni.get("draft", {}).get(str(season), [])
    board = {b["name"]: b["rank"] for b in state.get("board", {}).get("college", [])}
    per_round = max((p["pick"] for p in picks), default=0)
    emit(uni, f"{season}:draft_start", "draft_start", season=season, league="Pro", picks_total=len(picks))
    for pick in picks:
        p = uni["players"][pick["player"]]
        school = uni["teams"].get(uni.get("schools", {}).get(p["id"]), {})
        emit(uni, f"{season}:draft_pick:{pick['round']}:{pick['pick']}", "draft_pick", pick=(pick["round"] - 1) * per_round + pick["pick"],
             round=pick["round"], slot=pick["pick"], team=team_card(uni, pick["team"]), player_id=p["id"], name=p["name"],
             pos=p["pos"], school=stories.full_name(school), line=p.get("last_line", ""), rank=board.get(p["name"]))
    emit(uni, f"{season}:draft_end", "draft_end", season=season)
