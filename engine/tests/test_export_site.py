import json
import sys
import tempfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ENGINE / "tests"))

from cv.export import IdMap, export_site, load_league_folder  # noqa: E402
from cv.export.htmltables import parse_html  # noqa: E402
from cv.export.notable import notable_players  # noqa: E402
from cv.export.parse_box import parse_box  # noqa: E402
from cv.export.source import LeagueSource  # noqa: E402

PREP = ENGINE.parent / "fixtures" / "html-output" / "svprep"
RATING_NAMES = ["InsideScoring", "JumpShot", "FtShot", "3pUsage", "3pShot", "Handling", "Passing", "Quickness",
                "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping", "Strength",
                "Stamina", "Fouling"]
POT_NAMES = ["PotInside", "PotJumpShot", "PotFtShot", "Pot3pShot", "PotHandling", "PotPassing", "PotOReb",
             "PotDReb", "PotPostDefense", "PotPerimeterDefense", "PotStealing", "PotBlocking"]


def check(condition, message=""):
    if not condition:
        raise AssertionError(message)


def hand_player(fbpb_id, name, gp=30, gs=0, pts=5.0, reb=2.0, ast=1.0, fga=90, fgm=40):
    season = {"gp": gp, "gs": gs, "mpg": 20.0, "pts": pts, "reb": reb, "oreb": 0.5, "ast": ast, "stl": 0.5, "blk": 0.2,
              "tov": 1.0, "pf": 1.0, "fgm": fgm, "fga": fga, "ftm": 10, "fta": 14, "tpm": 3, "tpa": 10}
    return {"fbpb_id": str(fbpb_id), "name": name, "number": 5, "pos": "SG", "age": 17, "height": 76, "weight": 190,
            "exp": 2, "college": "", "hometown": "Nowhere, NE", "grades": {"ins": "C", "jps": "B"}, "pot_grades": {},
            "season": season, "career": dict(season, gp=gp * 2), "contract": []}


def hand_source(players, awards=()):
    roster = {"team_name": "Harbor", "w": 20, "l": 10, "players": players, "unavailable": []}
    source = LeagueSource(key="prep", title="Test Prep", season=2030, rosters={"5": roster})
    source.standings = [{"division": "", "team_ref": "5", "team_name": "Harbor", "w": 20, "l": 10, "pct": 0.667, "gb": 0.0,
                         "home": "10-5", "road": "10-5", "div": "", "conf": "", "pf": 60.0, "pa": 55.0, "diff": 5.0,
                         "streak": "W2", "last10": "7-3"}]
    source.season_awards = list(awards)
    return source


def test_id_map_is_stable_and_carries(tmp):
    path = Path(tmp) / "ids.json"
    first = IdMap(path)
    a = first.get("prep", "4051", "Josh Hall")
    b = first.get("prep", "4052", "Josh Hall")
    check(a != b and a.startswith("p_") and len(a) == 10, (a, b))
    check(first.get("prep", "4051", "Josh Hall") == a, "same key, same id")
    first.save()
    again = IdMap(path)
    check(again.get("prep", "4051", "Josh Hall") == a, "id must survive a reload")
    check(again.carry("prep", "4051", "Josh Hall", "college", "77") == a, "promotion keeps the id")
    check(again.get("college", "77", "Josh Hall") == a, "carried key resolves")
    check(again.carry("prep", "nope", "Nobody", "college", "1") is None, "unknown player cannot be carried")
    again.save()
    check(IdMap(path).lookup("college", "77", "Josh Hall") == a, "carry persisted")


def test_notable_rules():
    players = [hand_player(1, "Friend Bench", gs=0, pts=0.5), hand_player(2, "Regular Starter", gs=15, pts=3.0),
               hand_player(3, "Part Time Starter", gs=14, pts=3.0), hand_player(4, "Award Winner", gs=0, pts=3.0),
               hand_player(5, "All League", gs=0, pts=3.0), hand_player(6, "Plain Bench", gs=0, pts=1.0, fgm=5, fga=20),
               hand_player(7, "Barely Played", gp=3, gs=0, pts=30.0, fgm=30, fga=40)]
    awards = [{"award": "Most Improved Player", "group": "major", "fbpb_id": "4", "name": "Award Winner"},
              {"award": "All-League 2nd Team", "group": "all_league", "fbpb_id": "5", "name": "All League"},
              {"award": "GM of the Year", "group": "staff", "fbpb_id": "", "name": "Somebody"}]
    reasons = notable_players(hand_source(players, awards), {"1"})
    check("friend" in reasons["1"], "friends are always in")
    check("starter" in reasons["2"], "15 of 30 starts counts as regular")
    check("starter" not in reasons.get("3", []), "14 of 30 does not")
    check("award" in reasons["4"] and "all_league" in reasons["5"], reasons)
    check("6" not in reasons or reasons["6"] == ["top_rated"], reasons.get("6"))
    check("7" not in reasons, "three games is not enough to rate")


def test_top_fifty_cut():
    players = [hand_player(100 + i, f"Player {i}", gs=0, pts=float(i)) for i in range(60)]
    reasons = notable_players(hand_source(players), set())
    rated = {k for k, v in reasons.items() if "top_rated" in v}
    check(len(rated) == 50, len(rated))
    check("159" in rated and "100" not in rated, "highest scorers make it, lowest do not")


def test_box_parser_on_synthetic_page():
    html = """<html><body><table>
    <tr><td class=header>&nbsp;</td><td class=header>1</td><td class=header>2</td><td class=header>3</td><td class=header>4</td><td class=header>T</td></tr>
    <tr><td>Harbor</td><td>10</td><td>12</td><td>9</td><td>11</td><td>42</td></tr>
    <tr><td>Ridge</td><td>8</td><td>9</td><td>10</td><td>7</td><td>34</td></tr>
    <tr><td class=tableheader>Harbor</td></tr>
    <tr><td>Name</td><td>Min</td><td>FG</td><td>3P</td><td>FT</td><td>Reb</td><td>Ast</td><td>Stl</td><td>Blk</td><td>TO</td><td>PF</td><td>Pts</td></tr>
    <tr><td><a href="../players/player7.htm">Sam Lee</a></td><td>30</td><td>5-10</td><td>2-4</td><td>3-4</td><td>6</td><td>2</td><td>1</td><td>0</td><td>2</td><td>3</td><td>15</td></tr>
    <tr><td class=tableheader>Ridge</td></tr>
    <tr><td>Name</td><td>Min</td><td>FG</td><td>3P</td><td>FT</td><td>Reb</td><td>Ast</td><td>Stl</td><td>Blk</td><td>TO</td><td>PF</td><td>Pts</td></tr>
    <tr><td><a href="../players/player9.htm">Al Wu</a></td><td>25</td><td>4-9</td><td>0-1</td><td>0-0</td><td>3</td><td>5</td><td>0</td><td>1</td><td>1</td><td>2</td><td>8</td></tr>
    </table></body></html>"""
    box = parse_box(parse_html(html))
    check([t["name"] for t in box["teams"]] == ["Harbor", "Ridge"], box)
    sam = box["teams"][0]["players"][0]
    check((sam["fbpb_id"], sam["fgm"], sam["fga"], sam["tpm"], sam["ftm"], sam["fta"], sam["pts"], sam["tov"]) == ("7", 5, 10, 2, 3, 4, 15, 2), sam)
    check(box["teams"][1]["players"][0]["blk"] == 1, "second team parsed")


def test_end_to_end_export_is_valid_and_stable(tmp):
    out, state = Path(tmp) / "data", Path(tmp) / "state"
    source = load_league_folder(PREP, "prep")
    friends = {"prep:4051": {"avatar": {"skin": "s2"}, "bio": "Point guard."}}
    summary = export_site([source], out, state, friends=friends, ran_at="2030-04-01T00:00:00Z")
    check(summary["players"] == 11, summary)
    for name in ("universe", "home", "records"):
        check(json.loads((out / f"{name}.json").read_text())["season" if name != "records" else "all_time"] is not None, name)
    league = out / "leagues" / "prep"
    for name in ("standings", "schedule", "leaders", "rosters", "transactions", "awards", "champions"):
        json.loads((league / f"{name}.json").read_text())
    index = json.loads((out / "players" / "index.json").read_text())["players"]
    files = {p.stem for p in (out / "players").glob("p_*.json")}
    check({e["id"] for e in index} == files and len(files) == len(index), "index and player files agree")
    check([e["friend"] for e in index if e["name"] == "Josh Hall"] == [True], "friend flag")
    schedule = json.loads((league / "schedule.json").read_text())
    teams = {t["id"] for t in json.loads((out / "universe.json").read_text())["leagues"][0]["teams"]}
    check(len(teams) == 16, len(teams))
    check({g["home"] for g in schedule["games"] if g["phase"] != "allstar"} <= teams, "schedule uses known team ids")
    rosters = json.loads((league / "rosters.json").read_text())["teams"][0]["players"]
    check(any(not p["has_page"] for p in rosters), "bench players stay roster lines only")
    for entry in rosters:
        check((entry["player_id"] is not None) == entry["has_page"], entry)
    ids_before = (state / "player_ids.json").read_text()
    again = export_site([load_league_folder(PREP, "prep")], out, state, friends=friends, ran_at="2030-04-01T00:00:00Z")
    check(again["files_written"] == 0, f'second run rewrote {again["files_written"]} files')
    check((state / "player_ids.json").read_text() == ids_before, "ids must not change between runs")


def test_player_file_keeps_earlier_seasons(tmp):
    out, state = Path(tmp) / "data", Path(tmp) / "state"
    source = load_league_folder(PREP, "prep")
    export_site([source], out, state, ran_at="x")
    path = next((out / "players").glob("p_*.json"))
    data = json.loads(path.read_text())
    old = dict(data["seasons"][0], season=2028, pts=1.5)
    data["seasons"].insert(0, old)
    data["awards"].append({"season": 2028, "name": "Player of the Week"})
    path.write_text(json.dumps(data))
    export_site([load_league_folder(PREP, "prep")], out, state, ran_at="x")
    fresh = json.loads(path.read_text())
    check([s["season"] for s in fresh["seasons"]] == [2028, 2029], [s["season"] for s in fresh["seasons"]])
    check({"season": 2028, "name": "Player of the Week"} in fresh["awards"], "old awards stay")
    check(len(fresh["path"]) == 1 and fresh["path"][0]["from"] == 2028 and fresh["path"][0]["to"] == 2029, fresh["path"])


def test_codec_numbers_replace_grades(tmp):
    import test_codec_synthetic as synthetic
    from cv.codec import LeagueDat, snapshot
    data, _ = synthetic.build_save(archive={100: (2028, 2029)})
    league = synthetic.open_synthetic(data, tmp)
    check(isinstance(league, LeagueDat), "codec opens")
    snap = snapshot(league)
    check(set(snap["players"][0]["ratings"]) == set(RATING_NAMES) and set(snap["players"][0]["potentials"]) == set(POT_NAMES), "snapshot keys")
    player = hand_player(100, "Codec Kid", gs=30)
    source = hand_source([player])
    export_site([source], Path(tmp) / "out", Path(tmp) / "state", codec={"prep": snap}, ran_at="x")
    page = next((Path(tmp) / "out" / "players").glob("p_*.json"))
    body = json.loads(page.read_text())
    check(body["ratings_kind"] == "numbers" and body["ratings"]["JumpShot"] == snap["players"][0]["ratings"]["JumpShot"], body["ratings"])
    check(set(body["tendencies"]) == {"3pUsage", "Fouling"} and len(body["potentials"]) == 12, body["tendencies"])
    check([r["season"] for r in body["rating_history"]] == [2028, 2029], body.get("rating_history"))
    check(set(body["rating_history"][0]["ratings"]) <= set(RATING_NAMES) and "JumpShot" in body["rating_history"][0]["ratings"], body["rating_history"][0])
    check(body["dob"].startswith("3/14/"), body["dob"])


def boxed_source(lines):
    from datetime import date
    harbor = hand_player(7, "Sam Lee", gs=30, pts=20.0)
    ridge = {"team_name": "Ridge", "w": 10, "l": 20, "players": [hand_player(9, "Al Wu", gs=30)], "unavailable": []}
    source = hand_source([harbor])
    source.rosters["6"] = ridge
    source.games, source.boxes = [], {}
    for day, (sam, al, home_score, away_score) in enumerate(lines, start=20):
        box = f"{day}-1"
        source.games.append({"home": "Harbor", "away": "Ridge", "home_score": home_score, "away_score": away_score,
                             "phase": "regular", "date": date(2030, 1, day), "box": box, "played": True, "day": day, "slot": 0})
        base = {"pos": "SG", "min": 30, "reb": 4, "ast": 3, "stl": 1, "blk": 0, "tov": 2, "pf": 2,
                "fgm": 6, "fga": 12, "tpm": 2, "tpa": 5, "ftm": 2, "fta": 2}
        source.boxes[box] = {"teams": [
            {"name": "Harbor", "quarters": [], "players": [dict(base, fbpb_id="7", name="Sam Lee", pts=sam),
                                                           dict(base, fbpb_id="70", name="Bench Guy", pts=2, min=0)]},
            {"name": "Ridge", "quarters": [], "players": [dict(base, fbpb_id="9", name="Al Wu", pts=al)]}]}
    return source


def test_game_log_and_highs(tmp):
    from cv.export.build_gamelog import GAME_LOG_COLS, STATS_COLS
    out, state = Path(tmp) / "data", Path(tmp) / "state"
    export_site([boxed_source([(18, 9, 80, 70), (31, 12, 70, 75)])], out, state, ran_at="x")
    index = json.loads((out / "players" / "index.json").read_text())["players"]
    sam_id = next(p["id"] for p in index if p["name"] == "Sam Lee")
    sam = json.loads((out / "players" / f"{sam_id}.json").read_text())
    log = sam["game_log"]
    check(log["cols"] == GAME_LOG_COLS and (log["season"], log["level"]) == (2030, "prep"), log)
    at = {c: i for i, c in enumerate(log["cols"])}
    check([r[at["pts"]] for r in log["rows"]] == [18, 31], log["rows"])
    first = log["rows"][0]
    check(first[at["home"]] == 1 and first[at["tm"]] == 80 and first[at["op"]] == 70 and first[at["ph"]] == "r", first)
    check(first[at["oreb"]] is None and first[at["tm_fga"]] == 24 and first[at["tm_min"]] == 30, "team sums skip nothing, oreb unknown")
    check(sam["game_highs"]["pts"]["v"] == 31 and sam["game_highs"]["pts"]["g"] == log["rows"][1][0], sam["game_highs"])
    text = (out / "players" / f"{sam_id}.json").read_text()
    check("[" + json.dumps(first[0]) + ", " + str(first[1]) + ", " in text, "rows are written on one line")
    stats = json.loads((out / "leagues" / "prep" / "stats.json").read_text())
    check(stats["cols"] == STATS_COLS and len(stats["rows"]) == 2, stats)
    row = dict(zip(stats["cols"], stats["rows"][0]))
    check(row["name"] == "Sam Lee" and row["gp"] == 30 and row["pts"] == 2 * 40 + 3 + 10 and row["min"] == 600, row)

    del sam["game_log"]["rows"][1]
    sam["game_highs"]["reb"] = {"v": 22, "season": 2029, "level": "prep", "g": "g_old", "opp": "X"}
    (out / "players" / f"{sam_id}.json").write_text(json.dumps(sam))
    export_site([boxed_source([(10, 9, 80, 70), (12, 12, 70, 75), (14, 3, 60, 61)])], out, state, ran_at="x")
    again = json.loads((out / "players" / f"{sam_id}.json").read_text())
    check(len(again["game_log"]["rows"]) == 3, "new export rows replace the same games")
    check(again["game_highs"]["pts"]["v"] == 31 and again["game_highs"]["reb"]["v"] == 22, again["game_highs"])


def run():
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        print(name)
        with tempfile.TemporaryDirectory() as tmp:
            fn(tmp) if fn.__code__.co_argcount else fn()
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    run()
