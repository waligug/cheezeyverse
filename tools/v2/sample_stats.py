#!/usr/bin/env python3
"""Fill web/data/sample with game logs, career game highs and leagues/<key>/stats.json in the exporter's shapes.
Seeded, so a rerun writes the same bytes."""
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from cv.export.build_gamelog import GAME_LOG_COLS, HIGH_KEYS, STATS_COLS, game_highs  # noqa: E402
from cv.export.writer import write_json  # noqa: E402

SAMPLE = ROOT / "web" / "data" / "sample"
SEASON_START = date(2027, 10, 1)
FIRST_REGULAR_DAY = 15
FIRSTS = ["Andre", "Ben", "Caleb", "Dante", "Eli", "Felix", "Gabe", "Hugo", "Isaiah", "Jonah", "Kofi", "Luca", "Mateo",
          "Nate", "Omar", "Pablo", "Reggie", "Silas", "Tariq", "Uriel", "Vince", "Wes", "Xavier", "Yusuf", "Zeke"]
LASTS = ["Abbott", "Banks", "Cole", "Dorsey", "Ellis", "Frye", "Grant", "Hale", "Ingram", "Jett", "Kerr", "Lowe", "Mabry",
         "Nash", "Ortiz", "Pryor", "Quade", "Reyes", "Stokes", "Tate", "Ueda", "Vance", "Wolfe", "Yates", "Zamora"]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def spread(rng, total, games, cap=None):
    """Split a season total into per-game counts that add back up."""
    weights = [max(0.05, rng.gauss(1, 0.35)) for _ in range(games)]
    scale = total / sum(weights)
    out = [int(w * scale) for w in weights]
    fracs = [w * scale - int(w * scale) for w in weights]
    order = sorted(range(games), key=lambda i: fracs[i], reverse=True)
    for i in order[: max(0, round(total) - sum(out))]:
        out[i] += 1
    if cap is not None:
        out = [min(v, c) for v, c in zip(out, cap)]
    return out


def shooting(rng, pts, row):
    tp_share = min(0.45, 3 * row.get("tpm", 1) / max(row.get("pts", 1), 1))
    tpm = min(pts // 3, round(pts * tp_share / 3 + rng.uniform(-0.6, 0.6))) if pts >= 3 else 0
    ftm = min(pts - 3 * tpm, max(0, round(pts * 0.17 + rng.uniform(-1, 1))))
    if (pts - 3 * tpm - ftm) % 2:
        ftm += 1 if ftm < pts - 3 * tpm else -1
    two = max(0, (pts - 3 * tpm - ftm) // 2)
    fgm = two + tpm
    fga = max(fgm, round(fgm / max(row.get("fg_pct") or 0.45, 0.2) + rng.uniform(-1, 1)))
    tpa = min(fga, max(tpm, round(tpm / max(row.get("tp_pct") or 0.34, 0.15) + rng.uniform(-0.5, 0.8))))
    fta = max(ftm, round(ftm / max(row.get("ft_pct") or 0.7, 0.4) + rng.uniform(-0.4, 0.6)))
    return fgm, fga, tpm, tpa, ftm, fta


def schedule_games(league):
    path = SAMPLE / "leagues" / league / "schedule.json"
    return load(path)["games"] if path.exists() else []


def box_lines(league):
    lines = {}
    for path in sorted((SAMPLE / "leagues" / league / "games").glob("*.json")):
        box = load(path)
        for side, other in (("home", "away"), ("away", "home")):
            for line in box["box"][side]:
                if line.get("player_id"):
                    lines[line["player_id"]] = (box, side, other, line)
    return lines


def player_log(player, row, teams, day_now, sched, boxes):
    rng = random.Random(player["id"])
    team = player["team"]
    days = list(range(FIRST_REGULAR_DAY, day_now + 1))
    games = min(row["gp"], len(days))
    picked = sorted(rng.sample(days, games))
    pts = spread(rng, row["pts"] * games, games)
    reb = spread(rng, row["reb"] * games, games)
    oreb = spread(rng, (row.get("oreb") or row["reb"] * 0.25) * games, games, cap=reb)
    counts = {k: spread(rng, (row.get(k) or 0) * games, games) for k in ("ast", "stl", "blk", "tov")}
    minutes = [max(8, min(48, round(rng.gauss(row["mpg"], 3.5)))) for _ in range(games)]
    recent = {g["day"]: g for g in player.get("recent_games") or []}
    rows = []
    for i, day in enumerate(picked):
        real = next((g for g in sched if g["day"] == day and team in (g["home"], g["away"]) and g["status"] == "final"), None)
        if real:
            home = real["home"] == team
            gid, opp = real["id"], real["away"] if home else real["home"]
            tm, op = (real["home_score"], real["away_score"]) if home else (real["away_score"], real["home_score"])
        else:
            home = rng.random() < 0.5
            opp = rng.choice([t for t in teams if t != team])
            tm = round(rng.gauss(80, 9))
            op = tm + rng.choice([-1, 1]) * rng.randint(1, 16)
            gid = f"g_{player['level']}_{day}_{9 + i % 7}"
        line = {"pts": pts[i], "reb": reb[i], "oreb": oreb[i], "min": minutes[i], "pf": rng.randint(0, 4),
                **{k: v[i] for k, v in counts.items()}}
        if day in recent:
            r = recent[day]
            got = [int(x.split()[0]) for x in r["line"].split(", ")]
            line.update(pts=got[0], reb=got[1], ast=got[2], oreb=min(line["oreb"], got[1]))
            opp = r["opp"]
            if (r["result"] == "W") != (tm > op):
                tm, op = op, tm
        if player["id"] in boxes and boxes[player["id"]][0]["day"] == day:
            box, side, other, b = boxes[player["id"]]
            gid, opp, home = box["id"], box[other], side == "home"
            tm, op = box[side + "_score"], box[other + "_score"]
            line.update({k: b[k] for k in ("pts", "reb", "ast", "stl", "blk", "tov", "pf", "min")}, oreb=None)
            shots = (b["fgm"], b["fga"], b["tpm"], b["tpa"], b["ftm"], b["fta"])
        else:
            shots = shooting(rng, line["pts"], row)
        when = (SEASON_START + timedelta(days=day - 1)).isoformat()
        team_line = [240, round(rng.gauss(68, 6)), round(rng.gauss(21, 4)), round(rng.gauss(13, 3))]
        rows.append([gid, day, when, "r", opp, 1 if home else 0, tm, op, line["min"], line["pts"], line["reb"], line["oreb"],
                     line["ast"], line["stl"], line["blk"], line["tov"], line["pf"], *shots, *team_line])
    return {"season": row["season"], "level": row["level"], "cols": GAME_LOG_COLS, "rows": rows}


def older_highs(player, current_season):
    rng = random.Random(player["id"] + ":highs")
    highs = {}
    for row in player.get("seasons") or []:
        if row["season"] >= current_season or not row.get("gp"):
            continue
        for key in HIGH_KEYS:
            avg = row.get(key) or 0
            value = round(avg * rng.uniform(1.6, 2.1) + (1 if avg else 0))
            if value > 0 and value > highs.get(key, {}).get("v", 0):
                highs[key] = {"v": value, "season": row["season"], "level": row["level"],
                              "g": f"g_{row['level']}_{rng.randint(15, 180)}_{rng.randint(0, 9)}", "opp": None}
    return highs


def filler_rows(league, teams, have, rng, leaders):
    pool = [r["name"] for c in leaders.get("categories", []) for r in c["rows"] if not r["player_id"]]
    names = list(dict.fromkeys(pool)) + [f"{a} {b}" for a in FIRSTS for b in LASTS]
    used = set()
    rows = []
    for team in teams:
        for slot in range(max(0, 9 - have.get(team, 0))):
            name = next(n for n in names if n not in used)
            used.add(name)
            gp = rng.randint(14, 24)
            mpg = max(6.0, 34 - slot * 3.2 + rng.uniform(-3, 3))
            ppm = rng.uniform(0.25, 0.6)
            fga = round(mpg * ppm * gp / 2.1)
            fgm = round(fga * rng.uniform(0.38, 0.55))
            tpa = round(fga * rng.uniform(0.1, 0.4))
            tpm = min(fgm, round(tpa * rng.uniform(0.25, 0.42)))
            fta = round(fga * rng.uniform(0.15, 0.35))
            ftm = round(fta * rng.uniform(0.55, 0.85))
            reb = round(gp * mpg * rng.uniform(0.1, 0.33))
            rows.append([None, name, team, rng.choice(["PG", "SG", "SF", "PF", "C"]), 0, gp, gp if slot < 5 else 0,
                         round(mpg * gp), 2 * fgm + tpm + ftm, reb, round(reb * rng.uniform(0.15, 0.35)),
                         round(gp * mpg * rng.uniform(0.03, 0.2)), round(gp * rng.uniform(0.2, 1.6)),
                         round(gp * rng.uniform(0, 1.4)), round(gp * rng.uniform(0.6, 2.6)), round(gp * rng.uniform(1, 3)),
                         fgm, fga, tpm, tpa, ftm, fta])
    return rows


def page_row(player, row):
    gp = row["gp"]
    whole = lambda key: round((row.get(key) or 0) * gp)
    return [player["id"], player["name"], row["team"], player["pos"], 1 if player.get("friend") else 0, gp, row.get("gs", gp),
            whole("mpg"), whole("pts"), whole("reb"), whole("oreb"), whole("ast"), whole("stl"), whole("blk"), whole("tov"),
            whole("pf") or round(gp * 2.1), whole("fgm"), whole("fga"), whole("tpm"), whole("tpa"), whole("ftm"), whole("fta")]


def reconcile(row):
    """Older sample rows list more points than their makes add up to; lift FGM and FGA to match, keeping FG%."""
    made = 2 * row.get("fgm", 0) + row.get("tpm", 0) + row.get("ftm", 0)
    if not row.get("gp") or abs(made - row["pts"]) <= 0.5 or not row.get("fg_pct"):
        return
    row["fgm"] = round(max(row.get("tpm", 0), (row["pts"] - row.get("tpm", 0) - row.get("ftm", 0)) / 2), 1)
    row["fga"] = round(row["fgm"] / row["fg_pct"], 1)


def main():
    universe = load(SAMPLE / "universe.json")
    season, day_now = universe["season"], universe["day"]
    teams = {lg["key"]: [t["id"] for t in lg["teams"]] for lg in universe["leagues"]}
    stats = {key: [] for key in teams}
    have = {key: {} for key in teams}
    written = 0
    for path in sorted((SAMPLE / "players").glob("p_*.json")):
        player = load(path)
        for season_row in player.get("seasons") or []:
            reconcile(season_row)
        rows = [s for s in player.get("seasons") or [] if s["season"] == season and s["level"] == player["level"]]
        player.pop("game_log", None)
        highs = older_highs(player, season)
        if rows:
            row = rows[-1]
            log = player_log(player, row, teams[player["level"]], day_now, schedule_games(player["level"]), box_lines(player["level"]))
            player["game_log"] = log
            highs = game_highs(log, highs)
            stats[player["level"]].append(page_row(player, row))
            have[player["level"]][row["team"]] = have[player["level"]].get(row["team"], 0) + 1
        player["game_highs"] = highs
        written += write_json(path, player)
    for key, rows in stats.items():
        leaders = load(SAMPLE / "leagues" / key / "leaders.json")
        rows += filler_rows(key, teams[key], have[key], random.Random("stats:" + key), leaders)
        standings = load(SAMPLE / "leagues" / key / "standings.json")["teams"]
        body = {"league": key, "season": season, "team_games": max(t["w"] + t["l"] for t in standings), "cols": STATS_COLS, "rows": rows}
        written += write_json(SAMPLE / "leagues" / key / "stats.json", body)
    print(f"sample stats: {written} files written")


if __name__ == "__main__":
    main()
