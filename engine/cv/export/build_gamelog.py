from .build_league import game_id
from .qualify import leader_rules, team_games

GAME_LOG_COLS = ["g", "day", "date", "ph", "opp", "home", "tm", "op", "min", "pts", "reb", "oreb", "ast", "stl", "blk",
                 "tov", "pf", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "tm_min", "tm_fga", "tm_fta", "tm_tov"]
LINE_KEYS = GAME_LOG_COLS[8:23]
HIGH_KEYS = ["pts", "reb", "ast", "stl", "blk", "tpm"]
PHASE_CODES = {"regular": "r", "playoffs": "p"}
STATS_COLS = ["id", "name", "team", "pos", "friend", "gp", "gs", "min", "pts", "reb", "oreb", "ast", "stl", "blk", "tov",
              "pf", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "sid"]


def _team_sums(players):
    return [sum(p.get(k, 0) or 0 for p in players) for k in ("min", "fga", "fta", "tov")]


def _side_rows(ctx, game, team_id, opp_id, players, is_home):
    scores = (game["home_score"], game["away_score"]) if is_home else (game["away_score"], game["home_score"])
    head = [game_id(ctx, game), game["day"], game["date"].isoformat() if game["date"] else None,
            PHASE_CODES[game["phase"]], opp_id, 1 if is_home else 0, scores[0], scores[1]]
    sums = _team_sums(players)
    for p in players:
        if not p.get("fbpb_id") or not (p["played"] if "played" in p else p.get("min")):  # seconds round to 0 min
            continue
        yield p["fbpb_id"], head + [p.get(k) if k == "oreb" else p.get(k, 0) for k in LINE_KEYS] + sums


def game_logs(ctx):
    """{fbpb_id: [row, ...]} for every regular season and playoff game with a parsed box, oldest first."""
    logs = {}
    games = sorted((g for g in ctx.source.games if g["played"] and g["phase"] in PHASE_CODES and g["box"]),
                   key=lambda g: (g["day"], g["slot"]))
    for game in games:
        parsed = ctx.source.boxes.get(game["box"])
        if not parsed or len(parsed["teams"]) < 2:
            continue
        home, away = ctx.team_id(game["home"]), ctx.team_id(game["away"])
        sides = {ctx.team_id(t["name"]): t["players"] for t in parsed["teams"][:2]}
        for team_id, opp_id, is_home in ((home, away, True), (away, home, False)):
            for fbpb_id, row in _side_rows(ctx, game, team_id, opp_id, sides.get(team_id, []), is_home):
                logs.setdefault(fbpb_id, []).append(row)
    return logs


def game_log_block(ctx, rows):
    return {"season": ctx.season, "level": ctx.key, "cols": GAME_LOG_COLS, "rows": rows}


def merge_game_log(new, old):
    """Box pages can drop out of the HTML output; keep rows an earlier export saw for the same season and level."""
    if not old or old.get("cols") != GAME_LOG_COLS or (old.get("season"), old.get("level")) != (new["season"], new["level"]):
        return new
    seen = {r[0] for r in new["rows"]}
    rows = [r for r in old["rows"] if r[0] not in seen] + new["rows"]
    return {**new, "rows": sorted(rows, key=lambda r: (r[1], r[0]))}


def game_highs(log, old=None):
    """Career single-game highs: {stat: {v, season, level, g, opp}}. Ties keep the earlier game."""
    highs = dict(old or {})
    at = {c: i for i, c in enumerate(GAME_LOG_COLS)}
    for row in log["rows"]:
        for key in HIGH_KEYS:
            value = row[at[key]] or 0
            best = highs.get(key)
            if value > 0 and (best is None or value > best["v"]):
                highs[key] = {"v": value, "season": log["season"], "level": log["level"], "g": row[0], "opp": row[at["opp"]]}
    return highs


def season_totals(season):
    games = season.get("gp", 0)
    whole = lambda key: round((season.get(key) or 0) * games)
    out = {k: whole(k) for k in ("pts", "reb", "oreb", "ast", "stl", "blk", "tov", "pf")}
    out["min"] = whole("mpg")
    for key in ("fgm", "fga", "tpm", "tpa", "ftm", "fta"):
        out[key] = int(season.get(key) or 0)
    if out["fgm"] or out["ftm"]:
        out["pts"] = 2 * out["fgm"] + out["tpm"] + out["ftm"]
    return out


def player_totals(player):
    """This season's totals: exact when the source has them (ZenGM), else rebuilt from the per-game line."""
    exact = player.get("season_totals")
    if not exact:
        return season_totals(player["season"])
    return {k: int(exact.get(k) or 0) for k in ("pts", "reb", "oreb", "ast", "stl", "blk", "tov", "pf", "min",
                                                 "fgm", "fga", "tpm", "tpa", "ftm", "fta")}


def build_league_stats(ctx):
    """Every rostered player with games this season, as season totals. ZenGM totals are exact. FBPB3 counting stats
    other than shooting are per-game averages times games, so they can be off by one. sid is the stable key that
    breaks ties on every board."""
    rows = []
    for ref, roster in sorted(ctx.source.rosters.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        team = ctx.team(roster["team_name"], ref)["id"]
        for p in roster["players"]:
            season = p["season"]
            if not season.get("gp"):
                continue
            totals = player_totals(p)
            rows.append([ctx.player_id(p["fbpb_id"], p["name"]), p["name"], team, p["pos"], 1 if ctx.is_friend(p["fbpb_id"]) else 0,
                         season["gp"], season.get("gs", 0)] + [totals[k] for k in STATS_COLS[7:-1]] + [str(p["fbpb_id"])])
    games = team_games(ctx.source)
    return {"league": ctx.key, "season": ctx.season, "team_games": games, "qualify": leader_rules(ctx.key, games),
            "cols": STATS_COLS, "rows": rows}
