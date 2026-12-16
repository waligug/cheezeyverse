from ..season.traits import played
from .build_league import game_id, last_played_day
from .build_players import stat_line
from .qualify import leaders_of

STREAK_MIN = 5


def _record(row):
    return f'{row["w"]}-{row["l"]}'


def league_headlines(ctx):
    source, out = ctx.source, []
    standings = source.standings
    if standings and any(r["w"] + r["l"] for r in standings):
        top = max(standings, key=lambda r: (r["pct"], r["diff"]))
        out.append(f'{top["team_name"]} lead the {ctx.key} league at {_record(top)}.')
        streaks = [r for r in standings if r["streak"].startswith("W") and int(r["streak"][1:] or 0) >= STREAK_MIN]
        for r in sorted(streaks, key=lambda r: -int(r["streak"][1:]))[:1]:
            out.append(f'{r["team_name"]} have won {r["streak"][1:]} straight.')
        slump = [r for r in standings if r["streak"].startswith("L") and int(r["streak"][1:] or 0) >= STREAK_MIN]
        for r in sorted(slump, key=lambda r: -int(r["streak"][1:]))[:1]:
            out.append(f'{r["team_name"]} have lost {r["streak"][1:]} in a row.')
    points = next((c for c in leaders_of(source) if c["key"] == "pts" and c["rows"]), None)
    if points:
        top = points["rows"][0]
        out.append(f'{top["name"]} leads the {ctx.key} league in scoring at {top["value"]:.1f} a game.')
    return [{"text": text, "league": ctx.key} for text in out]


def last_day_results(ctx):
    day = last_played_day(ctx.source)
    return [g for g in ctx.source.games if g["played"] and g["day"] == day]


def result_headlines(ctx):
    games = last_day_results(ctx)
    if not games:
        return []
    blowout = max(games, key=lambda g: abs(g["home_score"] - g["away_score"]))
    winner, loser = ((blowout["home"], blowout["away"]) if blowout["home_score"] > blowout["away_score"]
                     else (blowout["away"], blowout["home"]))
    high, low = sorted((blowout["home_score"], blowout["away_score"]), reverse=True)
    return [{"text": f"{winner} beat {loser} {high}-{low} in the biggest win of the last day.", "league": ctx.key}]


def top_performers(ctx, limit=3):
    """Last-day box lines when box pages exist, else the league's scoring leaders."""
    lines = []
    for game in last_day_results(ctx):
        box = ctx.source.boxes.get(game["box"])
        for team in (box or {}).get("teams", []):
            for p in team["players"]:
                lines.append((p["pts"], p, ctx.team_id(team["name"]), game))
    if lines:
        best = sorted(lines, key=lambda x: -x[0])[:limit]
        return [{"player_id": ctx.player_id(p["fbpb_id"], p["name"]), "name": p["name"], "team": team, "league": ctx.key,
                 "line": f'{p["pts"]} pts, {p["reb"]} reb, {p["ast"]} ast', "day": game["day"], "g": game_id(ctx, game)}
                for _, p, team, game in best]
    points = next((c for c in leaders_of(ctx.source) if c["key"] == "pts"), {"rows": []})
    out = []
    for row in points["rows"][:limit]:
        entry = ctx.players.get(row["fbpb_id"])
        out.append({"player_id": ctx.player_id(row["fbpb_id"], row["name"]), "name": row["name"],
                    "team": ctx.team_id(row["team_name"], row["team_ref"]), "league": ctx.key,
                    "line": stat_line(entry[0]["season"]) + " (season average)" if entry else f'{row["value"]:.1f} pts'})
    return out


def friend_lines(ctx):
    out = []
    for fbpb_id in ctx.players:
        if not ctx.is_friend(fbpb_id):
            continue
        player, _, team = ctx.players[fbpb_id]
        game_line, dnp, seen = None, False, None
        for game in (g for g in last_day_results(ctx) if g["phase"] != "allstar"):
            sides = (ctx.source.boxes.get(game["box"]) or {}).get("teams", [])
            mine = [p for side in sides for p in side["players"] if p["fbpb_id"] == fbpb_id]
            team_played = any(ctx.team_id(side["name"]) == team["id"] for side in sides)
            if mine and played(dict({"min": 1}, **mine[0])):  # a few seconds round to 0 minutes
                p = mine[0]
                game_line, dnp, seen = f'{p["pts"]} pts, {p["reb"]} reb, {p["ast"]} ast', False, game
            elif (mine or team_played) and game_line is None:
                dnp, seen = True, game
        entry = {"player_id": ctx.player_id(fbpb_id, player["name"]), "name": player["name"], "team": team["id"],
                 "league": ctx.key, "line": "Did not play" if dnp else game_line or stat_line(player["season"]),
                 "window": "last_game" if dnp or game_line else "season"}
        if dnp:
            entry["dnp"] = True
        if seen and (dnp or game_line):
            entry.update(day=seen["day"], g=game_id(ctx, seen))
        out.append(entry)
    return out


def build_home(contexts, season, day, ran_at):
    headlines, performers, friends = [], [], []
    for ctx in contexts:
        headlines += result_headlines(ctx) + league_headlines(ctx)
        performers += top_performers(ctx)
        friends += friend_lines(ctx)
    return {"season": season, "day": day, "ran_at": ran_at, "headlines": headlines[:8],
            "top_performers": performers[:6], "friends": friends}
