"""Records, leader boards, player pages and the home feed built by cv.export from hand-made league sources."""
import json
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

from cv.export import export_site  # noqa: E402
from cv.export.build_players import RATING_KEYS, sim_history  # noqa: E402
from cv.export.qualify import leader_rules, pct_leaders, season_record_floor  # noqa: E402
from cv.export.source import LeagueSource  # noqa: E402

TEAMS = [("1", "Harbor"), ("2", "Ridge")]


def check(condition, message=""):
    if not condition:
        raise AssertionError(message)


def line(gp, pts, reb=3.0, ast=2.0, fgm=None, fga=None, tpm=0, tpa=0, ftm=0, fta=0, gs=None):
    fgm = fgm if fgm is not None else round((pts * gp - ftm - tpm) / 2)
    fga = fga if fga is not None else fgm * 2
    return {"gp": gp, "gs": gp if gs is None else gs, "mpg": 30.0, "pts": pts, "reb": reb, "oreb": 1.0, "ast": ast,
            "stl": 1.0, "blk": 0.5, "tov": 2.0, "pf": 2.0, "fgm": fgm, "fga": fga, "tpm": tpm, "tpa": tpa, "ftm": ftm, "fta": fta}


def player(fid, name, season, uni=None):
    return {"fbpb_id": str(fid), "name": name, "number": 5, "pos": "SF", "age": 20, "height": 78, "weight": 210, "exp": 1,
            "college": "", "hometown": "", "uni": uni or f"u_{fid}", "grades": {}, "pot_grades": {}, "season": season,
            "career": season, "contract": []}


def source(key, season, rosters, played, length=10, boxes=None):
    """`rosters` maps team ref to players. Every team has played `played` of `length` regular-season games."""
    src = LeagueSource(key=key, title=key, season=season)
    for ref, name in TEAMS:
        src.rosters[ref] = {"team_name": name, "w": played, "l": 0, "players": rosters.get(ref, []), "unavailable": []}
        src.standings.append({"division": "", "team_ref": ref, "team_name": name, "w": played, "l": 0, "pct": 1.0,
                              "gb": 0.0, "home": "", "road": "", "div": "", "conf": "", "pf": 0.0, "pa": 0.0,
                              "diff": 0.0, "streak": "", "last10": ""})
    for n in range(length):
        box = str(n + 1) if n < played else ""
        src.games.append({"home": "Harbor", "away": "Ridge", "home_score": 80 if box else None,
                          "away_score": 70 if box else None, "phase": "regular", "date": date(season, 11, 1) + timedelta(days=n),
                          "box": box, "played": bool(box), "day": n + 1, "slot": 0})
    src.boxes = boxes or {}
    return src


def box_line(p, pts, mins=30):
    return {"fbpb_id": p["fbpb_id"], "name": p["name"], "pos": "SF", "min": mins, "pts": pts, "reb": 5, "ast": 3,
            "stl": 1, "blk": 0, "tpm": 1, "fgm": 4, "fga": 9, "tpa": 3, "ftm": 1, "fta": 2, "oreb": 1, "tov": 1, "pf": 2}


def records_of(out):
    return {b["key"]: b for b in json.loads((Path(out) / "records.json").read_text())["leagues"]}


def table(block, part, key):
    return next(t for t in block[part] if t["key"] == key)


def test_season_averages_follow_the_season(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    star = lambda s: {"1": [player(1, "Chuma Okonkwo", s), player(3, "Role Player", line(5, 9.0))],
                      "2": [player(2, "Steady Guard", line(5, 20.0))]}
    export_site([source("pro", 2026, star(line(5, 36.6)), played=5, length=40)], out, state, ran_at="x")
    early = table(records_of(out)["pro"], "season_bests", "pts")["rows"]
    check(not early, f"five games of forty is too early for a season record: {early}")
    export_site([source("pro", 2026, star(line(24, 28.8)), played=24, length=40)], out, state, ran_at="x")
    rows = table(records_of(out)["pro"], "season_bests", "pts")["rows"]
    check(rows[0]["name"] == "Chuma Okonkwo" and rows[0]["value"] == 28.8 and rows[0]["live"], rows[0])
    check(all(r["value"] != 36.6 for r in rows), "the early 36.6 must not stick")
    check(season_record_floor(24, 40, False) == 17 and season_record_floor(5, 40, False) == 10, "floors")
    check(season_record_floor(40, 40, True) == 28, "a finished season needs 70% of the schedule")


def test_career_spans_real_seasons_per_league(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    rookie = lambda s: {"1": [player(7, "Lawrence Robinson", s, uni="u_law")]}
    export_site([source("prep", 2026, rookie(line(10, 10.0)), played=10, length=10)], out, state, ran_at="x")
    export_site([source("prep", 2027, rookie(line(10, 12.0)), played=10, length=10)], out, state, ran_at="x")
    row = table(records_of(out)["prep"], "career", "pts")["rows"][0]
    check(row["span"] == "2026-2027" and row["value"] == 220 and row["gp"] == 20, row)
    seasons = table(records_of(out)["prep"], "season_bests", "pts")["rows"]
    check([r["season"] for r in seasons] == [2027, 2026], seasons)


def test_leagues_stay_apart_and_friends_are_flagged(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    prep = source("prep", 2026, {"1": [player(1, "Prep Kid", line(8, 12.0))], "2": [player(2, "Friend Kid", line(8, 3.0))]},
                  played=8, length=10)
    pro = source("pro", 2026, {"1": [player(1, "Pro Star", line(8, 30.0))]}, played=8, length=10)
    export_site([prep, pro], out, state, friends={"prep:2": {"avatar": None, "bio": None}}, ran_at="x")
    blocks = records_of(out)
    check(list(blocks) == ["prep", "pro"], list(blocks))
    names = {r["name"] for r in table(blocks["prep"], "career", "pts")["rows"]}
    check(names == {"Prep Kid", "Friend Kid"}, names)
    check([r["friend"] for r in table(blocks["prep"], "career", "pts")["rows"]] == [False, True], "friend flag")
    check({r["name"] for r in table(blocks["pro"], "career", "pts")["rows"]} == {"Pro Star"}, "pro has its own board")


def test_game_highs_link_and_give_pages(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    bench = player(9, "Bench Bomber", line(2, 4.0, gs=0))
    starter = player(1, "Starter", line(2, 15.0))
    boxes = {"1": {"teams": [{"name": "Harbor", "quarters": [], "players": [box_line(bench, 31, mins=12), box_line(starter, 10)]},
                             {"name": "Ridge", "quarters": [], "players": []}]},
             "2": {"teams": [{"name": "Harbor", "quarters": [], "players": [box_line(bench, 0, mins=0), box_line(starter, 20)]},
                             {"name": "Ridge", "quarters": [], "players": []}]}}
    src = source("prep", 2026, {"1": [starter, bench]}, played=2, length=10, boxes=boxes)
    export_site([src], out, state, ran_at="x")
    high = table(records_of(out)["prep"], "game_highs", "pts")["rows"][0]
    check(high["name"] == "Bench Bomber" and high["value"] == 31 and high["day"] == 1 and high["opp"], high)
    check(high["player_id"] and (out / "players" / f'{high["player_id"]}.json').exists(), "record holders get a page")
    blocks = records_of(out)
    check(all(r["player_id"] for part in ("career", "season_bests", "game_highs") for t in blocks["prep"][part]
              for r in t["rows"]), "every record row links")


def test_shooting_boards_need_real_volume(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    volume = player(1, "Volume Shooter", line(13, 12.0, fgm=40, fga=80))
    tiny = player(2, "Friend Dunker", line(13, 2.3, fgm=13, fga=22))
    src = source("prep", 2026, {"1": [volume], "2": [tiny]}, played=13, length=30)
    rules = leader_rules("prep", 13)
    check(rules["fga"] == 59 and rules["games"] == 7, rules)
    fg = next(c for c in pct_leaders(src) if c["key"] == "fg_pct")
    check([r["name"] for r in fg["rows"]] == ["Volume Shooter"], fg["rows"])
    export_site([src], out, state, ran_at="x")
    leaders = json.loads((out / "leagues" / "prep" / "leaders.json").read_text())
    fg = next(c for c in leaders["categories"] if c["key"] == "fg_pct")
    check([r["name"] for r in fg["rows"]] == ["Volume Shooter"] and fg["rows"][0]["player_id"], fg)
    stats = json.loads((out / "leagues" / "prep" / "stats.json").read_text())
    check(stats["qualify"]["fga"] == 59, stats["qualify"])


def test_old_pages_stay_in_the_index(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    rosters = lambda gs: {"1": [player(1, "Lawrence Robinson", line(4, 6.0, gs=gs))] + [
        player(10 + i, f"Filler {i}", line(4, 10.0 + i)) for i in range(60)]}
    export_site([source("prep", 2026, rosters(4), played=4, length=30)], out, state, ran_at="x")
    index = {e["name"]: e["id"] for e in json.loads((out / "players" / "index.json").read_text())["players"]}
    check("Lawrence Robinson" in index, "a regular starter gets a page")
    export_site([source("prep", 2026, rosters(0), played=8, length=30)], out, state, ran_at="x")
    entries = json.loads((out / "players" / "index.json").read_text())["players"]
    files = {p.stem for p in (out / "players").glob("p_*.json")}
    check({e["id"] for e in entries} == files and len(entries) == len(files), "index lists every page")
    page = json.loads((out / "players" / f'{index["Lawrence Robinson"]}.json').read_text())
    check(page["current"]["gp"] == 4 and "returning" in page["reasons"], page["reasons"])


def test_rating_history_grows_per_sim():
    old = [{"season": 2026, "day": 28, "ratings": {"JumpShot": 40}}, {"season": 2026, "day": 42, "ratings": {"JumpShot": 40}}]
    seed = [{"season": 2026, "day": 14, "ratings": {"JumpShot": 39}}]
    out = sim_history(old, seed, {"season": 2026, "day": 56, "ratings": {"JumpShot": 42}})
    check([(h["day"], h["ratings"]["JumpShot"]) for h in out] == [(14, 39), (28, 40), (56, 42)], out)
    again = sim_history(out, seed, {"season": 2026, "day": 56, "ratings": {"JumpShot": 42}})
    check(again == out, "re-running the same sim changes nothing")


def test_friend_history_and_dnp_on_home(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    friend = player(2, "Dodger Manson", line(3, 1.0))
    other = player(1, "Starter", line(3, 15.0))
    boxes = {str(n): {"teams": [{"name": "Harbor", "quarters": [], "players": [box_line(other, 12), box_line(friend, 0, mins=0)]},
                                {"name": "Ridge", "quarters": [], "players": []}]} for n in (1, 2, 3)}
    src = source("prep", 2026, {"1": [other, friend]}, played=3, length=10, boxes=boxes)
    codec = {"prep": {"players": [{"codec_id": 2, "dob": "", "ratings": {**dict.fromkeys(RATING_KEYS, 50), "3pUsage": 1, "Fouling": 1},
                                   "potentials": {}, "archive": []}]}}
    seed = [{"season": 2026, "day": 0, "ratings": {"JumpShot": 47}}]
    export_site([src], out, state, friends={"prep:2": {"avatar": None, "bio": None, "rating_seed": seed}}, codec=codec, ran_at="x")
    home = json.loads((out / "home.json").read_text())
    mine = next(f for f in home["friends"] if f["name"] == "Dodger Manson")
    check(mine["line"] == "Did not play" and mine["dnp"], mine)
    pid = mine["player_id"]
    page = json.loads((out / "players" / f"{pid}.json").read_text())
    check([h["day"] for h in page["rating_history"]] == [0, 3], page["rating_history"])


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            print(name)
            with tempfile.TemporaryDirectory() as tmp:
                fn(tmp) if fn.__code__.co_argcount else fn()
    print("all record tests passed")


if __name__ == "__main__":
    run()
