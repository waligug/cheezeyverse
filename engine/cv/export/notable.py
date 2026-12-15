import math

from .qualify import leaders_of

TOP_RATED_COUNT = 50
MIN_GAMES_SHARE = 0.25


def efficiency(season):
    """Per-game efficiency: pts + reb + ast + stl + blk - tov - missed shots. None without games."""
    games = season.get("gp") or 0
    if not games:
        return None
    missed = (season.get("fga", 0) - season.get("fgm", 0) + season.get("fta", 0) - season.get("ftm", 0)) / games
    return (season.get("pts", 0) + season.get("reb", 0) + season.get("ast", 0) + season.get("stl", 0)
            + season.get("blk", 0) - season.get("tov", 0) - missed)


def team_games(roster):
    return roster["w"] + roster["l"] or max((p["season"].get("gp", 0) for p in roster["players"]), default=0)


def notable_players(source, friend_ids):
    """{fbpb_id: [reasons]} - friends always; AI players when they start regularly (GS at least half of
    his team's games), made an all-league team, won a season award, sit on a league leader board, or rate in the
    league's top 50."""
    reasons = {}

    def add(fbpb_id, why):
        if fbpb_id:
            reasons.setdefault(fbpb_id, [])
            if why not in reasons[fbpb_id]:
                reasons[fbpb_id].append(why)

    rated = []
    most_games = max((p["season"].get("gp", 0) for r in source.rosters.values() for p in r["players"]), default=0)
    for roster in source.rosters.values():
        games = team_games(roster)
        for p in roster["players"]:
            season = p["season"]
            if p["fbpb_id"] in friend_ids:
                add(p["fbpb_id"], "friend")
            if games and season.get("gs", 0) > 0 and season["gs"] >= math.ceil(games / 2):
                add(p["fbpb_id"], "starter")
            score = efficiency(season)
            if score is not None and season["gp"] >= MIN_GAMES_SHARE * most_games:
                rated.append((score, p["fbpb_id"]))
    for _, fbpb_id in sorted(rated, reverse=True)[:TOP_RATED_COUNT]:
        add(fbpb_id, "top_rated")
    for category in leaders_of(source):
        for row in category["rows"]:
            add(row.get("fbpb_id"), "leader")
    for award in source.season_awards:
        if award["group"] == "staff":
            continue
        add(award["fbpb_id"], "all_league" if award["group"] == "all_league" else "award")
    return reasons
