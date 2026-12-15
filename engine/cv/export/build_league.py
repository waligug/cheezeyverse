from .qualify import leader_rules, leaders_of, team_games


def _iso(day):
    return day.isoformat() if day else None


def build_standings(ctx):
    rows = []
    for row in ctx.source.standings:
        team = ctx.team(row["team_name"], row["team_ref"])
        rows.append({"team": team["id"], "division": team["division"] or row["division"] or 0, "w": row["w"], "l": row["l"],
                     "pct": row["pct"], "gb": row["gb"], "ppg": row["pf"], "opp_ppg": row["pa"], "diff": row["diff"],
                     "home": row["home"], "road": row["road"], "streak": row["streak"], "last10": row["last10"]})
    playoff = [{"team": ctx.team_id(r["team_name"], r["team_ref"]), "w": r["w"], "l": r["l"]}
               for r in ctx.source.playoff_standings]
    return {"league": ctx.key, "season": ctx.season, "day": last_played_day(ctx.source), "teams": rows,
            "playoff_teams": playoff}


def last_played_day(source):
    return max((g["day"] for g in source.games if g["played"]), default=0)


def game_id(ctx, game):
    return f"g_{ctx.key}_{game['day']}_{game['slot']}"


def side_label(ctx, game, side):
    return game[side] if game["phase"] == "allstar" else ctx.team_id(game[side])


def build_schedule(ctx):
    games = []
    for g in ctx.source.games:
        games.append({"id": game_id(ctx, g), "day": g["day"], "date": _iso(g["date"]), "phase": g["phase"],
                      "home": side_label(ctx, g, "home"), "away": side_label(ctx, g, "away"),
                      "status": "final" if g["played"] else "scheduled",
                      "home_score": g["home_score"], "away_score": g["away_score"], "has_box": g["box"] in ctx.source.boxes})
    return {"league": ctx.key, "season": ctx.season, "games": games}


def build_leaders(ctx):
    categories = []
    for category in leaders_of(ctx.source):
        rows = [{"player_id": ctx.player_id(r["fbpb_id"], r["name"]), "name": r["name"],
                 "team": ctx.team_id(r["team_name"], r["team_ref"]), "value": r["value"],
                 **{k: r[k] for k in ("made", "tried") if k in r}} for r in category["rows"]]
        categories.append({"key": category["key"], "label": category["label"], "rows": rows})
    teams = [{"label": c["label"], "rows": [{"team": ctx.team_id(r["team_name"], r["team_ref"]), "value": r["value"]}
                                            for r in c["rows"]]} for c in ctx.source.team_leaders]
    return {"league": ctx.key, "season": ctx.season, "qualify": leader_rules(ctx.key, team_games(ctx.source)),
            "categories": categories, "team_categories": teams}


def build_box(ctx, game):
    parsed = ctx.source.boxes.get(game["box"])
    if not parsed or len(parsed["teams"]) < 2:
        return None
    sides = {}
    for team in parsed["teams"][:2]:
        sides[team["name"] if game["phase"] == "allstar" else ctx.team_id(team["name"])] = team
    home, away = side_label(ctx, game, "home"), side_label(ctx, game, "away")
    out = {"id": game_id(ctx, game), "league": ctx.key, "day": game["day"], "home": home, "away": away,
           "home_score": game["home_score"], "away_score": game["away_score"],
           "quarters": {"home": sides.get(home, {}).get("quarters", []), "away": sides.get(away, {}).get("quarters", [])},
           "box": {}}
    for label, team_id in (("home", home), ("away", away)):
        lines = []
        for p in sides.get(team_id, {}).get("players", []):
            lines.append({"player_id": ctx.player_id(p["fbpb_id"], p["name"]), "name": p["name"],
                          "friend": ctx.is_friend(p["fbpb_id"]), **{k: v for k, v in p.items() if k not in ("fbpb_id", "name")}})
        out["box"][label] = lines
    return out


def build_transactions(ctx):
    rows = [{"date": _iso(t["date"]), "team": ctx.team_id(t["team_name"], t["team_ref"]), "kind": t["kind"],
             "text": t["text"], **{k: t[k] for k in ("pos", "name", "salary", "years") if k in t}}
            for t in ctx.source.transactions]
    return {"league": ctx.key, "season": ctx.season, "transactions": rows}


def build_awards(ctx):
    def named(entry):
        who = entry["fbpb_id"]
        out = {k: v for k, v in entry.items() if k not in ("team_ref", "team_name", "fbpb_id")}
        return {**out, "player_id": ctx.player_id(who, entry["name"]), "team": ctx.team_id(entry["team_name"], entry["team_ref"])}
    weekly = [{"award": w["award"], "rows": [named({**r, "date": _iso(r["date"]), "award": w["award"], "group": "weekly", "tier": 0})
                                             for r in w["rows"]]} for w in ctx.source.weekly_awards]
    return {"league": ctx.key, "season": ctx.season, "season_awards": [named(a) for a in ctx.source.season_awards],
            "weekly": weekly}


def build_champions(ctx):
    rows = [{"season": c["season"], "champion": ctx.team_id(c["champion"]["team_name"], c["champion"]["team_ref"]),
             "champion_wins": c["champion_wins"], "opponent": ctx.team_id(c["opponent"]["team_name"], c["opponent"]["team_ref"]),
             "opponent_wins": c["opponent_wins"], "mvp": c["mvp"], "mvp_pos": c["mvp_pos"]} for c in ctx.source.champions]
    bracket = ctx.source.playoffs or {"season": ctx.season, "rounds": []}
    rounds = [{"name": r["name"], "series": [
        {side: {"team": ctx.team_id(s[side]["team_name"], s[side]["team_ref"]), "seed": s[side]["seed"], "wins": s[side]["wins"]}
         for side in ("a", "b")} for s in r["series"]]} for r in bracket["rounds"]]
    return {"league": ctx.key, "champions": rows, "playoffs": {"season": bracket["season"], "rounds": rounds}}
