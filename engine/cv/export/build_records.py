from .build_players import career_totals

ALL_TIME = [("pts", "Career points", "pts_total"), ("reb", "Career rebounds", "reb_total"),
            ("ast", "Career assists", "ast_total"), ("stl", "Career steals", "stl_total"),
            ("blk", "Career blocks", "blk_total")]
GAME_HIGHS = [("pts", "Points in a game"), ("reb", "Rebounds in a game"), ("ast", "Assists in a game"),
              ("stl", "Steals in a game"), ("blk", "Blocks in a game"), ("tpm", "Threes in a game")]
SEASON_BESTS = [("pts", "Points per game in a season"), ("reb", "Rebounds per game in a season"),
                ("ast", "Assists per game in a season")]
TOP_ROWS = 10


def _ident(row):
    return row.get("player_id") or row["name"]


def career_rows(contexts):
    rows = {key: [] for key, _, _ in ALL_TIME}
    for ctx in contexts:
        for fbpb_id, (player, _, _) in ctx.players.items():
            games = player["career"].get("gp", 0)
            if not games:
                continue
            totals = career_totals(player["career"])
            for key, _, field in ALL_TIME:
                rows[key].append({"name": player["name"], "player_id": ctx.player_id(fbpb_id, player["name"]),
                                  "value": totals[field], "span": f'{ctx.season - player["exp"]}-{ctx.season}'})
    return rows


def merge_rows(previous, fresh):
    merged = {_ident(r): r for r in previous}
    for row in fresh:
        old = merged.get(_ident(row))
        merged[_ident(row)] = row if old is None or row["value"] >= old["value"] else old
    return sorted(merged.values(), key=lambda r: (-r["value"], r["name"]))[:TOP_ROWS]


def game_records(contexts):
    best = {}
    for ctx in contexts:
        for game in ctx.source.games:
            box = ctx.source.boxes.get(game["box"]) if game["box"] else None
            for side in (box or {}).get("teams", []):
                for p in side["players"]:
                    for key, label in GAME_HIGHS:
                        if p.get(key, 0) > best.get(label, {"value": 0})["value"]:
                            best[label] = {"label": label, "value": p[key], "name": p["name"],
                                           "player_id": ctx.player_id(p["fbpb_id"], p["name"]), "season": ctx.season,
                                           "league": ctx.key}
    return list(best.values())


def season_records(contexts):
    best = {}
    for ctx in contexts:
        for player, roster, _ in ctx.players.values():
            games = roster["w"] + roster["l"]
            stats = player["season"]
            if not games or stats.get("gp", 0) < games / 2:
                continue
            for key, label in SEASON_BESTS:
                if stats.get(key, 0) > best.get(label, {"value": 0})["value"]:
                    best[label] = {"label": label, "value": stats[key], "name": player["name"],
                                   "player_id": ctx.player_id(player["fbpb_id"], player["name"]), "season": ctx.season,
                                   "league": ctx.key}
    return list(best.values())


def build_records(contexts, previous=None):
    previous = previous or {}
    fresh = career_rows(contexts)
    old_tables = {t["key"]: t["rows"] for t in previous.get("all_time", [])}
    all_time = [{"key": key, "label": label, "rows": merge_rows(old_tables.get(key, []), fresh[key])}
                for key, label, _ in ALL_TIME]
    records = {r["label"]: r for r in previous.get("season_records", [])}
    for row in game_records(contexts) + season_records(contexts):
        if row["label"] not in records or row["value"] > records[row["label"]]["value"]:
            records[row["label"]] = row
    return {"all_time": all_time, "season_records": list(records.values()),
            "hall_of_fame": previous.get("hall_of_fame", [])}
