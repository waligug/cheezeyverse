"""records.json: per league, career totals, best season averages and single-game highs from the record book."""
from .context import LEAGUE_NAMES
from .qualify import season_record_floor, shown

CAREER = (("pts", "Points"), ("reb", "Rebounds"), ("ast", "Assists"), ("stl", "Steals"), ("blk", "Blocks"),
          ("tpm", "Threes made"))
SEASON = (("pts", "Points per game"), ("reb", "Rebounds per game"), ("ast", "Assists per game"),
          ("stl", "Steals per game"), ("blk", "Blocks per game"), ("tpm", "Threes per game"))
GAME = (("pts", "Points"), ("reb", "Rebounds"), ("ast", "Assists"), ("stl", "Steals"), ("blk", "Blocks"),
        ("tpm", "Threes made"))
PARTS = ("career", "season_bests", "game_highs")
TOP_ROWS = 10
LEAGUE_ORDER = ("prep", "college", "pro")


def _ranked(rows):
    """Best first, ties share a rank. Keeps the top ten plus every friend further down."""
    rows.sort(key=lambda r: (-r["_sort"], r.get("gp", 0), r["name"]))
    out, last, rank = [], None, 0
    for i, row in enumerate(rows, 1):
        if row["_sort"] != last:
            rank, last = i, row["_sort"]
        if rank <= TOP_ROWS or row["friend"]:
            out.append({"rank": rank, **{k: v for k, v in row.items() if k != "_sort"}})
    return out


def _who(key, entry):
    return {"_key": key, "name": entry["name"], "friend": bool(entry.get("friend"))}


def _span(first, last):
    return str(first) if first == last else f"{first}-{last}"


def career_tables(entries):
    tables = []
    for key, label in CAREER:
        rows = []
        for who, e in entries:
            seasons = sorted(e["seasons"].items(), key=lambda kv: int(kv[0]))
            value = sum(s.get(key, 0) for _, s in seasons)
            if value > 0:
                first, last = int(seasons[0][0]), int(seasons[-1][0])
                rows.append({**_who(who, e), "value": value, "_sort": value, "gp": sum(s["gp"] for _, s in seasons),
                             "seasons": len(seasons), "from": first, "to": last, "span": _span(first, last)})
        tables.append({"key": key, "label": label, "rows": _ranked(rows)})
    return tables


def season_tables(entries, info_of, current):
    tables = []
    for key, label in SEASON:
        rows = []
        for who, e in entries:
            for season, s in e["seasons"].items():
                info = info_of(season) or {}
                floor = season_record_floor(info.get("played", s["gp"]), info.get("length", 0), info.get("final", True))
                if s["gp"] < floor or not s.get(key):
                    continue
                average = s[key] / s["gp"]
                rows.append({**_who(who, e), "value": shown(average, 1), "_sort": round(average, 4), "gp": s["gp"],
                             "season": int(season), "team": s.get("team"),
                             "live": int(season) == current and not info.get("final", True)})
        tables.append({"key": key, "label": label, "rows": _ranked(rows)})
    return tables


def game_tables(entries):
    tables = []
    for key, label in GAME:
        rows = [{**_who(who, e), "value": e["highs"][key]["v"], "_sort": e["highs"][key]["v"],
                 **{k: e["highs"][key][k] for k in ("season", "day", "game", "opp")}}
                for who, e in entries if key in e.get("highs", {})]
        tables.append({"key": key, "label": label, "rows": _ranked(rows)})
    return tables


def league_records(book, key, season):
    entries = book.entries(key)
    info = book.season_info(key, season) or {}
    floor = season_record_floor(info.get("played", 0), info.get("length", 0), info.get("final", False))
    return {"key": key, "name": LEAGUE_NAMES.get(key, key), "season": season,
            "rules": {"season_games": floor, "length": info.get("length", 0), "played": info.get("played", 0),
                      "final": bool(info.get("final"))},
            "career": career_tables(entries),
            "season_bests": season_tables(entries, lambda s: book.season_info(key, s), season),
            "game_highs": game_tables(entries)}


def holders(book, key, season):
    """Book keys of everyone in a league's top ten anywhere, so each one gets a player page."""
    block = league_records(book, key, season)
    return {r["_key"] for part in PARTS for t in block[part] for r in t["rows"] if r["rank"] <= TOP_ROWS}


def build_records(book, seasons, link, previous=None):
    """`seasons` maps league key to its current season; `link(league, book_key)` gives a page id or None."""
    keys = sorted(set(book.leagues) | set(seasons), key=lambda k: (LEAGUE_ORDER.index(k) if k in LEAGUE_ORDER else 9, k))
    current = max(seasons.values(), default=0)
    leagues = []
    for key in keys:
        block = league_records(book, key, seasons.get(key, current))
        for part in PARTS:
            for table in block[part]:
                table["rows"] = [{"player_id": link(key, r["_key"]), **{k: v for k, v in r.items() if k != "_key"}}
                                 for r in table["rows"]]
        leagues.append(block)
    return {"version": 2, "season": current, "leagues": leagues, "hall_of_fame": (previous or {}).get("hall_of_fame", [])}
