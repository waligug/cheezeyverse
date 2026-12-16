from types import SimpleNamespace

from .build_gamelog import game_highs, game_log_block, merge_game_log
from .build_league import last_played_day
from .notable import efficiency
from .qualify import shown

RATING_KEYS = ["InsideScoring", "JumpShot", "FtShot", "3pShot", "Handling", "Passing", "Quickness", "PostDefense",
               "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping", "Strength", "Stamina"]
GRADE_TO_RATING = {"ins": "InsideScoring", "jps": "JumpShot", "fts": "FtShot", "3ps": "3pShot", "hnd": "Handling",
                   "pas": "Passing", "orb": "OReb", "drb": "DReb", "psd": "PostDefense", "prd": "PerimeterDefense",
                   "stl": "Stealing", "blk": "Blocking", "qkn": "Quickness", "jmp": "Jumping", "str": "Strength",
                   "sta": "Stamina"}


def pct(made, tried):
    return round(made / tried, 3) if tried else 0.0


def per_game(total, games):
    return shown(total / games, 1) if games else 0.0


def season_row(ctx, team_id, stats):
    games = stats.get("gp", 0)
    row = {"season": ctx.season, "level": ctx.key, "team": team_id, "gp": games, "gs": stats.get("gs", 0),
           "mpg": stats.get("mpg", 0.0), "pts": stats.get("pts", 0.0), "reb": stats.get("reb", 0.0),
           "oreb": stats.get("oreb", 0.0), "dreb": stats["dreb"] if "dreb" in stats else round(stats.get("reb", 0.0) - stats.get("oreb", 0.0), 1),
           "ast": stats.get("ast", 0.0), "stl": stats.get("stl", 0.0), "blk": stats.get("blk", 0.0),
           "tov": stats.get("tov", 0.0), "pf": stats.get("pf", 0.0)}
    for made, tried, prefix in (("fgm", "fga", "fg"), ("tpm", "tpa", "tp"), ("ftm", "fta", "ft")):
        row[made], row[tried] = per_game(stats.get(made, 0), games), per_game(stats.get(tried, 0), games)
        row[f"{prefix}_pct"] = pct(stats.get(made, 0), stats.get(tried, 0))
    for key in ("per", "ts", "usage", "ewa"):
        if key in stats:
            row[key] = stats[key]
    return row


def blank_row(season, level, team):
    """A season with no games yet, like the first export of that season writes it."""
    return season_row(SimpleNamespace(season=season, key=level), team, {})


def unset_depth(season, team):
    """His spot on a team he has not played for yet: no role or minutes rank until games count."""
    return {"role": None, "role_name": None, "tier": None, "tier_name": "Not set yet", "spot": None, "gs": 0, "gp": 0,
            "team_games": 0, "mpg": 0.0, "minutes_rank": None, "season": season, "team": team}


def seed_page(friend, season):
    """A first page from the engine's own record, for a friend no league export has seen yet."""
    ratings, tend = friend.get("ratings") or {}, friend.get("tendencies") or {}
    level, team = friend.get("level"), friend.get("team")
    return {"id": friend["id"], "name": friend.get("name", ""), "friend": True, "level": level, "team": team,
            "pos": friend.get("pos", ""), "number": friend.get("jersey"), "height": friend.get("height"),
            "weight": friend.get("weight"), "age": friend.get("age"), "exp": 0, "college": "",
            "hometown": friend.get("hometown"), "nationality": friend.get("nationality", ""), "bio": None,
            "avatar": friend.get("avatar") or None, "ratings": {k: ratings[k] for k in RATING_KEYS if k in ratings},
            "ratings_kind": "numbers", "grades": {}, "tendencies": {k: tend[k] for k in ("3pUsage", "Fouling") if k in tend},
            "potentials": dict(friend.get("potentials") or {}), "contract": [], "current": blank_row(season, level, team),
            "career": career_totals({}), "seasons": [], "awards": [], "reasons": ["friend"], "path": [],
            "ref": {"league": level, "fbpb_id": str((friend.get("save") or {}).get("fid") or "")},
            "dob": friend.get("dob"), "depth": unset_depth(season, team)}


def career_totals(stats):
    games = stats.get("gp", 0)
    points = 2 * stats.get("fgm", 0) + stats.get("tpm", 0) + stats.get("ftm", 0)  # FGM includes threes
    return {"gp": games, "gs": stats.get("gs", 0), "pts_total": points,
            "reb_total": round(stats.get("reb", 0.0) * games), "ast_total": round(stats.get("ast", 0.0) * games),
            "stl_total": round(stats.get("stl", 0.0) * games), "blk_total": round(stats.get("blk", 0.0) * games),
            "pts": stats.get("pts", 0.0), "reb": stats.get("reb", 0.0), "ast": stats.get("ast", 0.0),
            "fg_pct": pct(stats.get("fgm", 0), stats.get("fga", 0)), "tp_pct": pct(stats.get("tpm", 0), stats.get("tpa", 0)),
            "ft_pct": pct(stats.get("ftm", 0), stats.get("fta", 0)), "totals_are_estimates": True}


def career_from_seasons(seasons, career):
    """Every regular season on the page added up, across Prep, College and Pro. Keeps the league's own line if it
    knows more games (FBPB3 saves remember seasons from before the site)."""
    games = sum(r["gp"] for r in seasons)
    if games <= career.get("gp", 0):
        return career
    total = lambda k: sum(r.get(k, 0) * r["gp"] for r in seasons)
    made = {k: round(total(k)) for k in ("fgm", "fga", "tpm", "tpa", "ftm", "fta")}
    return {"gp": games, "gs": sum(r.get("gs", 0) for r in seasons), "pts_total": round(total("pts")),
            "reb_total": round(total("reb")), "ast_total": round(total("ast")), "stl_total": round(total("stl")),
            "blk_total": round(total("blk")), "pts": shown(total("pts") / games, 1), "reb": shown(total("reb") / games, 1),
            "ast": shown(total("ast") / games, 1), "fg_pct": pct(made["fgm"], made["fga"]),
            "tp_pct": pct(made["tpm"], made["tpa"]), "ft_pct": pct(made["ftm"], made["fta"]),
            "totals_are_estimates": True}


def stat_line(stats):
    if not stats.get("gp"):
        return "no games yet"
    return f'{stats["pts"]:.1f} pts, {stats["reb"]:.1f} reb, {stats["ast"]:.1f} ast'


def player_awards(ctx, fbpb_id):
    out = [{"season": ctx.season, "name": a["award"]} for a in ctx.source.season_awards
           if a["fbpb_id"] == fbpb_id and a["group"] != "staff"]
    for weekly in ctx.source.weekly_awards:
        out += [{"season": ctx.season, "name": weekly["award"], "date": r["date"].isoformat()}
                for r in weekly["rows"] if r["fbpb_id"] == fbpb_id]
    return out


def ratings_for(ctx, fbpb_id, player):
    codec = ctx.codec_players.get(int(fbpb_id)) if fbpb_id.isdigit() else None
    if codec:
        r = codec["ratings"]
        return ({k: r[k] for k in RATING_KEYS}, {"3pUsage": r["3pUsage"], "Fouling": r["Fouling"]},
                codec["potentials"], "numbers")
    shown = {GRADE_TO_RATING[k]: v for k, v in player["grades"].items() if k in GRADE_TO_RATING}
    if shown and all(str(v).isdigit() for v in shown.values()):
        return {k: int(v) for k, v in shown.items()}, {}, {}, "numbers"
    return {}, {}, {}, "grades"


def grades_of(player, rating_kind):
    if rating_kind != "grades":
        return {}
    return {"current": {GRADE_TO_RATING[k]: v for k, v in player["grades"].items() if k in GRADE_TO_RATING},
            "potential": player["pot_grades"]}


def path_history(seasons):
    path = []
    for row in sorted(seasons, key=lambda s: s["season"]):
        if path and path[-1]["level"] == row["level"] and path[-1]["team"] == row["team"]:
            path[-1]["to"] = row["season"]
        else:
            path.append({"level": row["level"], "team": row["team"], "from": row["season"], "to": row["season"]})
    return path


def merge_previous(new, old, season):
    """Carry what earlier exports knew: other seasons' stat rows and awards, avatar and bio when this one has none."""
    if not old:
        return new
    current = {(s["season"], s["level"]) for s in new["seasons"]}
    kept = [s for s in old.get("seasons", []) if (s["season"], s["level"]) not in current]
    new["seasons"] = sorted(kept + new["seasons"], key=lambda s: (s["season"], s["level"]))
    new["awards"] = [a for a in old.get("awards", []) if a["season"] != season] + new["awards"]
    for key in ("avatar", "bio"):
        if new.get(key) is None and old.get(key) is not None:
            new[key] = old[key]
    new["path"] = path_history(new["seasons"])
    return new


def sim_history(old, seed, point):
    """A ratings point for every sim that changed something, oldest first. Repeats of the last point are dropped."""
    points = {}
    for h in (seed or []) + (old or []):
        if h.get("ratings"):
            points[(h["season"], h.get("day") if h.get("day") is not None else -1)] = h
    points[(point["season"], point["day"])] = point
    out = []
    for key in sorted(points):
        h = points[key]
        if not out or (out[-1]["ratings"], out[-1].get("height")) != (h["ratings"], h.get("height")):
            out.append(h)
    return out


def attach_game_log(out, ctx, rows, previous):
    log = merge_game_log(game_log_block(ctx, rows or []), (previous or {}).get("game_log"))
    old_highs = (previous or {}).get("game_highs") or {}
    if log["rows"]:
        out["game_log"] = log
    elif (previous or {}).get("game_log"):
        out["game_log"] = previous["game_log"]
    highs = game_highs(log, old_highs) if log["rows"] else old_highs
    if highs:
        out["game_highs"] = highs


def build_player(ctx, fbpb_id, previous=None, log_rows=None):
    player, roster, team = ctx.players[fbpb_id]
    pid = ctx.player_id(fbpb_id, player["name"])
    friend = ctx.friend_info(fbpb_id)
    ratings, tendencies, potentials, rating_kind = ratings_for(ctx, fbpb_id, player)
    codec = ctx.codec_players.get(int(fbpb_id)) if fbpb_id.isdigit() else None
    seasons = [season_row(ctx, team["id"], player["season"])] if player["season"].get("gp") else []
    out = {"id": pid, "name": player["name"], "friend": friend is not None, "level": ctx.key, "team": team["id"],
           "pos": player["pos"], "number": player["number"], "height": player["height"], "weight": player["weight"],
           "age": player["age"], "exp": player["exp"], "college": player["college"], "hometown": player["hometown"], "nationality": player.get("nationality", ""),
           "bio": (friend or {}).get("bio"), "avatar": (friend or {}).get("avatar"),
           "ratings": ratings, "ratings_kind": rating_kind, "grades": grades_of(player, rating_kind), "tendencies": tendencies, "potentials": potentials,
           "contract": player["contract"], "current": season_row(ctx, team["id"], player["season"]),
           "career": career_totals(player["career"]), "seasons": seasons, "awards": player_awards(ctx, fbpb_id),
           "reasons": ctx.notable.get(fbpb_id, []), "ref": {"league": ctx.key, "fbpb_id": fbpb_id}}
    if codec:
        out["dob"] = codec["dob"]
        out["rating_history"] = [{"season": r["season"], "height": r["height"], "weight": r["weight"],
                                  "ratings": {k: r["ratings"][k] for k in RATING_KEYS if k in r.get("ratings", {})}}
                                 for r in codec["archive"]]
        if not codec["archive"] and ratings:
            out["rating_history"] = sim_history(
                (previous or {}).get("rating_history"), (friend or {}).get("rating_seed"),
                {"season": ctx.season, "day": last_played_day(ctx.source), "level": ctx.key, "height": player["height"],
                 "weight": player["weight"], "ratings": ratings})
    out["path"] = path_history(out["seasons"])
    attach_game_log(out, ctx, log_rows, previous)
    out = merge_previous(out, previous, ctx.season)
    out["career"] = career_from_seasons(out["seasons"], out["career"])
    return out


def index_entry(player):
    """The avatar carries the jersey number so every portrait drawn from the index wears the same one."""
    number, look = player.get("number"), player["avatar"]
    if look and number is not None:
        look = {**look, "number": number}
    return {"id": player["id"], "name": player["name"], "team": player["team"], "level": player["level"],
            "pos": player["pos"], "number": number, "friend": player["friend"], "avatar": look,
            "line": stat_line(player["current"])}


def build_roster_lines(ctx):
    teams = []
    for ref, roster in sorted(ctx.source.rosters.items(), key=lambda kv: int(kv[0])):
        team = ctx.team(roster["team_name"], ref)
        lines = []
        for p in roster["players"]:
            pid = ctx.player_id(p["fbpb_id"], p["name"])
            score = efficiency(p["season"])
            lines.append({"player_id": pid, "name": p["name"], "pos": p["pos"], "number": p["number"], "age": p["age"],
                          "height": p["height"], "weight": p["weight"], "exp": p["exp"], "gp": p["season"].get("gp", 0),
                          "gs": p["season"].get("gs", 0), "line": stat_line(p["season"]),
                          "eff": round(score, 1) if score is not None else None, "has_page": pid is not None})
        teams.append({"team": team["id"], "name": roster["team_name"], "w": roster["w"], "l": roster["l"], "players": lines})
    return {"league": ctx.key, "season": ctx.season, "teams": teams}
