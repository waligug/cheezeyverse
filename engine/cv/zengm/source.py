"""world.json to the same shape cv.export reads from FBPB3's HTML (LeagueSource), saved as html/source.json."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from ..codec.constants import POTENTIALS, RATINGS
from ..export.qualify import shown
from ..season import traits
from .world import add_career, ranked, record

SOURCE_FILE = "source.json"
GRADES = ((90, "A+"), (85, "A"), (80, "A-"), (75, "B+"), (70, "B"), (65, "B-"), (60, "C+"), (55, "C"), (50, "C-"),
          (45, "D+"), (40, "D"), (35, "D-"), (30, "F+"), (0, "F"))
GRADE_OF = {"ins": "InsideScoring", "jps": "JumpShot", "fts": "FtShot", "3ps": "3pShot", "hnd": "Handling",
            "pas": "Passing", "orb": "OReb", "drb": "DReb", "psd": "PostDefense", "prd": "PerimeterDefense",
            "stl": "Stealing", "blk": "Blocking", "qkn": "Quickness", "jmp": "Jumping", "str": "Strength", "sta": "Stamina"}
POT_OF = {"ins": "PotInside", "jps": "PotJumpShot", "fts": "PotFtShot", "3ps": "Pot3pShot", "hnd": "PotHandling",
          "pas": "PotPassing", "orb": "PotOReb", "drb": "PotDReb", "psd": "PotPostDefense", "prd": "PotPerimeterDefense",
          "stl": "PotStealing", "blk": "PotBlocking"}
LEADERS = (("min", "Minutes"), ("pts", "Points"), ("reb", "Rebounds"), ("ast", "Assists"), ("stl", "Steals"),
           ("blk", "Blocks"), ("tov", "Turnovers"))
PCTS = (("fg_pct", "FG%", "fgm", "fga"), ("ft_pct", "FT%", "ftm", "fta"), ("tp_pct", "3P%", "tpm", "tpa"))
POSITIONS = {1: "C", 2: "PF", 3: "SF", 4: "SG", 5: "PG"}
SEASON_TOTALS = ("gp", "gs", "min", "pts", "reb", "oreb", "ast", "stl", "blk", "tov", "pf", "fgm", "fga", "tpm", "tpa",
                 "ftm", "fta")


def grade(value):
    return next(g for floor, g in GRADES if (value or 0) >= floor)


def game_date(season, day):
    return (date(season, 10, 15) + timedelta(days=max(0, day - 1))).isoformat()


def per_game(t):
    gp = max(1, t.get("gp", 0))
    out = {k: shown(t.get(k, 0) / gp, 1) for k in ("pts", "oreb", "reb", "ast", "stl", "blk", "tov", "pf")}
    out.update(gp=t.get("gp", 0), gs=t.get("gs", 0), mpg=shown(t.get("min", 0) / gp, 1),
               plus_minus=shown(t.get("pm", 0) / gp, 1), dreb=shown((t.get("reb", 0) - t.get("oreb", 0)) / gp, 1), **{k: t.get(k, 0) for k in ("fgm", "fga", "ftm", "fta", "tpm", "tpa")})
    shots = t.get("fga", 0) + 0.44 * t.get("fta", 0)
    out["ts"] = round(t.get("pts", 0) / (2 * shots), 3) if shots else 0.0
    return out


def box_book(world, players):
    """Per universe id, from this season's box scores: regular season double-doubles, stop and money games (and how
    many games they cover), and the playoff lines. A friend's first trait look starts from these."""
    phase = {str(g["gid"]): g.get("phase") for g in world.get("schedule", [])}
    out = {}
    for gid, box in sorted((world.get("boxes") or {}).items()):
        kind = phase.get(str(gid))
        if kind not in ("regular", "playoffs"):
            continue
        for side in box.get("teams", []):
            for p in side.get("players", []):
                line = p.get("line") or {}
                if not traits.played(line):
                    continue
                row = out.setdefault(str(players.get(str(p["sid"]), {}).get("uni", f"sid:{p['sid']}")), {"post": {}})
                if kind == "playoffs":
                    traits.add_line(row["post"], line)
                    continue
                seen = {}
                traits.add_line(seen, line)
                row["ev_gp"] = row.get("ev_gp", 0) + 1
                for k in traits.EVENTS:
                    row[k] = row.get(k, 0) + seen[k]
    return out


def build(world, uni=None):
    season, teams = world["season"], {t["id"]: t for t in world["teams"]}
    ref = lambda tid: teams[tid]["ref"]
    name = lambda tid: teams[tid]["name"]
    players = world["players"]
    who = lambda sid: {"fbpb_id": str(sid), "name": players.get(str(sid), {}).get("name", "")}
    side = lambda tid: {"team_ref": ref(tid), "team_name": name(tid)}

    games = []
    slots = {}
    for g in sorted(world["schedule"], key=lambda g: (g["day"], g["gid"])):
        res = world["results"].get(str(g["gid"]))
        slot = slots[g["day"]] = slots.get(g["day"], -1) + 1
        games.append({"home": name(g["home"]), "away": name(g["away"]), "home_score": res["home"] if res else None,
                      "away_score": res["away"] if res else None, "phase": g["phase"], "date": game_date(season, g["day"]),
                      "box": str(g["gid"]) if res else "", "played": bool(res), "day": g["day"], "slot": slot})
    boxes = {}
    for gid, box in world["boxes"].items():
        boxes[gid] = {"teams": [{"name": name(s["tid"]), "quarters": s["qtrs"],
                                 "players": [{**who(p["sid"]), "pos": p["pos"], **p["line"]} for p in s["players"]]}
                                for s in box["teams"]]}

    rows = record(world)
    order = ranked(world, rows)
    standings = []
    lead = rows[order[0]] if order else {"w": 0, "l": 0}
    for tid in order:
        r = rows[tid]
        gp = r["w"] + r["l"]
        streak = ""
        if r["seq"]:
            last, n = r["seq"][-1], 0
            for x in reversed(r["seq"]):
                if x != last:
                    break
                n += 1
            streak = f"{'W' if last else 'L'}{n}"
        ten = r["seq"][-10:]
        standings.append({"division": str(teams[tid].get("division", "")), **side(tid), "w": r["w"], "l": r["l"],
                          "pct": round(r["w"] / gp, 3) if gp else 0.0,
                          "gb": ((lead["w"] - r["w"]) + (r["l"] - lead["l"])) / 2, "home": f"{r['hw']}-{r['hl']}",
                          "road": f"{r['w'] - r['hw']}-{r['l'] - r['hl']}", "div": f"{r['dw']}-{r['dl']}",
                          "conf": f"{r['w']}-{r['l']}", "pf": shown(r["pf"] / gp, 1) if gp else 0.0,
                          "pa": shown(r["pa"] / gp, 1) if gp else 0.0,
                          "diff": shown((r["pf"] - r["pa"]) / gp, 1) if gp else 0.0, "streak": streak,
                          "last10": f"{sum(ten)}-{len(ten) - sum(ten)}"})
    playoff_rows = record(world, "playoffs")
    playoff_standings = [{"division": "", **side(t), "w": playoff_rows[t]["w"], "l": playoff_rows[t]["l"], "pct": 0.0,
                          "gb": 0.0, "home": "", "road": "", "div": "", "conf": "", "pf": 0.0, "pa": 0.0, "diff": 0.0,
                          "streak": "", "last10": ""} for t in order if playoff_rows[t]["w"] + playoff_rows[t]["l"]]

    stats = world["stats"]
    most = max((s["gp"] for s in stats.values()), default=0)
    qualified = [sid for sid, s in stats.items() if s["gp"] >= max(1, most // 2)]
    leaders = []
    for key, label in LEADERS:
        top = sorted(qualified, key=lambda sid: (-stats[sid].get(key, 0) / stats[sid]["gp"], sid))[:10]
        leaders.append({"key": key, "label": label, "rows": [
            {"rank": n, **who(sid), **side(stats[sid]["team"]), "value": shown(stats[sid].get(key, 0) / stats[sid]["gp"], 1)}
            for n, sid in enumerate(top, 1)]})
    for key, label, made, tried in PCTS:
        pool = [sid for sid in qualified if stats[sid].get(tried, 0) >= max(1, most)]
        top = sorted(pool, key=lambda sid: (-stats[sid][made] / stats[sid][tried], sid))[:10]
        leaders.append({"key": key, "label": label, "rows": [
            {"rank": n, **who(sid), **side(stats[sid]["team"]), "value": round(stats[sid][made] / stats[sid][tried], 3)}
            for n, sid in enumerate(top, 1)]})

    team_tot = {tid: {} for tid in teams}
    for s in stats.values():
        for k in ("reb", "ast", "stl", "blk", "tov", "fgm", "fga", "tpm", "tpa", "ftm", "fta"):
            team_tot[s["team"]][k] = team_tot[s["team"]].get(k, 0) + s.get(k, 0)
    team_games = {tid: max(1, rows[tid]["w"] + rows[tid]["l"]) for tid in teams}
    team_leaders = []
    for label, fn, low in (("Points", lambda t: rows[t]["pf"] / team_games[t], False),
                           ("Points Allowed", lambda t: rows[t]["pa"] / team_games[t], True),
                           ("Rebounds", lambda t: team_tot[t].get("reb", 0) / team_games[t], False),
                           ("Assists", lambda t: team_tot[t].get("ast", 0) / team_games[t], False),
                           ("Steals", lambda t: team_tot[t].get("stl", 0) / team_games[t], False),
                           ("Blocks", lambda t: team_tot[t].get("blk", 0) / team_games[t], False),
                           ("Turnovers", lambda t: team_tot[t].get("tov", 0) / team_games[t], True),
                           ("FG%", lambda t: team_tot[t].get("fgm", 0) / max(1, team_tot[t].get("fga", 0)), False),
                           ("3P%", lambda t: team_tot[t].get("tpm", 0) / max(1, team_tot[t].get("tpa", 0)), False),
                           ("FT%", lambda t: team_tot[t].get("ftm", 0) / max(1, team_tot[t].get("fta", 0)), False)):
        top = sorted(teams, key=lambda t: (fn(t) if low else -fn(t), t))
        team_leaders.append({"label": label, "rows": [{"rank": n, **side(t), "value": shown(fn(t), 3 if "%" in label else 1)}
                                                      for n, t in enumerate(top, 1)]})

    career = add_career(world.get("career"), stats, players)
    seen = box_book(world, players)
    uid = lambda sid: str(players[sid].get("uni", f"sid:{sid}"))
    rosters = {}
    by_team = {}
    for sid, p in players.items():
        if p.get("team") in teams:
            by_team.setdefault(p["team"], []).append(sid)
    for tid, t in teams.items():
        roster = []
        for sid in sorted(by_team.get(tid, []), key=lambda s: (-stats.get(s, {}).get("min", 0), int(s))):
            p, r = players[sid], players[sid].get("ratings", {})
            pots = players[sid].get("potentials", {})
            roster.append({**who(sid), "number": p.get("number") or 0, "pos": p.get("pos", ""), "age": p.get("age") or 0,
                           "height": p.get("height") or 0, "weight": p.get("weight") or 0, "exp": p.get("exp", 0),
                           "college": "", "hometown": p.get("hometown", ""),
                           "nationality": p.get("nationality", ""), "uni": p.get("uni", ""),
                           "grades": {c: grade(r.get(k)) for c, k in GRADE_OF.items()},
                           "pot_grades": {c: grade(pots.get(k)) for c, k in POT_OF.items()},
                           "season": per_game(stats[sid]) if sid in stats else {}, "career": per_game(career[uid(sid)]) if uid(sid) in career else {},
                           "totals": dict(career.get(uid(sid), {}), **seen.get(uid(sid), {})),
                           "season_totals": {k: v for k, v in stats.get(sid, {}).items() if k in SEASON_TOTALS},
                           "contract": p.get("contract") or []})
        out = sorted(s for s in world.get("injuries", {}) if players.get(s, {}).get("team") == tid)
        hurt = [[players[s]["name"], world["injuries"][s]["type"], str(max(1, round(world["injuries"][s]["games"] / 3))),
                 f"{world['injuries'][s]['games']} games"] for s in out]
        rosters[t["ref"]] = {"team_name": t["name"], "w": rows[tid]["w"], "l": rows[tid]["l"], "players": roster,
                             "unavailable": hurt, "unavailable_ids": [str(s) for s in out]}

    award_rows = []
    for a in world.get("season_awards", []):
        team = players.get(str(a["sid"]), {}).get("team")
        if team in teams:
            award_rows.append({"award": a["award"], "group": a["group"], "tier": a["tier"], "pos": a["pos"], **who(a["sid"]),
                               **side(team)})
    weekly = [{"award": "Player of the Week", "rows": [
        {"date": game_date(season, w["day"]), "pos": w["pos"], **who(w["sid"]),
         **side(players.get(str(w["sid"]), {}).get("team")), **{k: w[k] for k in ("ppg", "rpg", "apg", "spg", "bpg")}}
        for w in reversed(world.get("weekly", [])) if players.get(str(w["sid"]), {}).get("team") in teams]}] \
        if world.get("weekly") else []

    champions = []
    for c in world.get("champions", []):
        if c["champion"] in teams and c["runner_up"] in teams:
            mvp = players.get(str(c.get("mvp")), {})
            champions.append({"season": c["season"], "champion": side(c["champion"]), "champion_wins": c["champion_wins"],
                              "opponent": side(c["runner_up"]), "opponent_wins": c["opponent_wins"],
                              "mvp_pos": mvp.get("pos", ""), "mvp": mvp.get("name", "")})
    po = world.get("playoffs")
    bracket = {}
    if po:
        bracket = {"season": po["season"], "rounds": [
            {"name": r["name"], "series": [{x: {"seed": s[x]["seed"], **side(s[x]["team"]), "wins": s[x]["wins"]}
                                            for x in ("a", "b")} for s in r["series"]]} for r in po["rounds"]]}
    from ..season.audit import stat_audit
    return {"audit": stat_audit(world), "highlights": highlight_rows(world, who, side), "key": world["league"], "title": world["league"].title(), "page_date": game_date(season, max(1, world["day"])),
            "standings": standings, "playoff_standings": playoff_standings, "games": games, "leaders": leaders,
            "team_leaders": team_leaders, "rosters": rosters, "season_awards": award_rows, "weekly_awards": weekly,
            "champions": champions, "playoffs": bracket, "transactions": [], "boxes": boxes, "season": season}


def highlight_rows(world, who, side):
    games = {str(g["gid"]): g for g in world["schedule"]}
    out = []
    for h in world.get("highlights", []):
        sid = (h.get("sids") or [None])[0]
        text, kind = h.get("text", ""), h["kind"]
        row = {"day": h["day"], "kind": kind, "rivalry": bool(h.get("rivalry")), "text": text, "phase": "allstar",
               "fbpb_id": "", "name": "", "team_ref": "", "team_name": "", "opp_ref": "", "opp_name": "", "score": "",
               "won": False, "overtimes": 0, "play": "", "contest": ""}
        if sid is not None:
            row.update(who(sid))
        g, res = games.get(str(h.get("gid"))), world["results"].get(str(h.get("gid")))
        if g and res:
            win = g["home"] if res["home"] > res["away"] else g["away"]
            box = world["boxes"].get(str(g["gid"]), {"teams": []})
            tid = next((s["tid"] for s in box["teams"] for p in s["players"] if p["sid"] == sid), win)
            opp = g["away"] if tid == g["home"] else g["home"]
            line = next((p["line"] for s in box["teams"] for p in s["players"] if p["sid"] == sid), {})
            row.update(side(tid), opp_ref=side(opp)["team_ref"], opp_name=side(opp)["team_name"], phase=g["phase"],
                       score=f"{max(res['home'], res['away'])}-{min(res['home'], res['away'])}", won=tid == win,
                       overtimes=res.get("ot", 0), **{k: line.get(k, 0) for k in ("pts", "reb", "ast", "stl", "blk")})
            if kind == "clutch":
                row["play"] = text.split(" made ", 1)[-1]
                row["kind"] = "clutch" if "game-winning" in text else "tying"
        elif sid is not None and world["players"].get(str(sid), {}).get("team"):
            row.update(side(world["players"][str(sid)]["team"]), contest=text.split(" won the ", 1)[-1])
        out.append(row)
    return out


def snapshot(world):
    """The codec-snapshot shape the site exporter reads numeric ratings from."""
    numbers = {t["id"]: int(t["ref"]) for t in world["teams"]}
    out = []
    for sid, p in world["players"].items():
        out.append({"codec_id": int(sid), "name": p["name"], "first": p["name"].split(" ")[0],
                    "last": p["name"].split(" ", 1)[-1], "dob": p.get("dob") or "", "team": numbers.get(p.get("team"), 0),
                    "position": p.get("pos", ""), "height": p.get("height") or 0, "weight": p.get("weight") or 0,
                    "exp": p.get("exp", 0), "inactive": 0,
                    "ratings": {k: p.get("ratings", {}).get(k, 0) for k in RATINGS},
                    "potentials": {k: p.get("potentials", {}).get(k, 0) for k in POTENTIALS}, "contract": [], "archive": []})
    return {"players": out, "season_day": (world["season"], world["day"])}


def write_source(folder, world, uni=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / SOURCE_FILE).write_text(json.dumps(build(world, uni)), encoding="utf-8")
    return folder
