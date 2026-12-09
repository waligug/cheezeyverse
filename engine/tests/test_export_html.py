import sys
from collections import Counter
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

from cv.export.htmltables import read_page, sections  # noqa: E402
from cv.export.parse_awards import (parse_champions, parse_playoffs, parse_season_awards,  # noqa: E402
                                    parse_weekly_awards)
from cv.export.parse_roster import parse_roster  # noqa: E402
from cv.export.parse_schedule import assign_days, parse_schedule  # noqa: E402
from cv.export.parse_standings import parse_standings  # noqa: E402
from cv.export.parse_stats import parse_leaders, parse_team_leaders  # noqa: E402
from cv.export.parse_transactions import parse_transactions  # noqa: E402

FIXTURES = ENGINE.parent / "fixtures" / "html-output"
PREP = FIXTURES / "svprep"
REHEARSAL = FIXTURES / "cv-rehearsal-2026-09-19"


def check(condition, message=""):
    if not condition:
        raise AssertionError(message)


def test_standings():
    rows = parse_standings(read_page(PREP / "standings.htm"))
    check(len(rows) == 16, len(rows))
    top = rows[0]
    check((top["team_name"], top["w"], top["l"], top["pct"], top["streak"], top["last10"]) == ("Portland", 28, 2, 0.933, "W9", "9-1"), top)
    check(all(r["w"] + r["l"] == 30 for r in rows), "every team plays 30")
    check(sum(r["w"] for r in rows) == sum(r["l"] for r in rows), "wins must equal losses")
    divisions = parse_standings(read_page(REHEARSAL / "playoffstandings.htm"))
    check({r["division"] for r in divisions} == {"North", "South"}, "division headers")
    check(divisions[0]["team_name"] == "Generals", divisions[0])


def test_schedule_matches_standings():
    games = assign_days(parse_schedule(read_page(PREP / "schedule.htm")))
    check(len(games) == 281, len(games))
    from cv.export.source import load_league_folder
    games = load_league_folder(PREP, "prep").games
    allstar = [g for g in games if g["phase"] == "allstar"]
    check([(g["home"], g["away"]) for g in allstar] == [("West", "East")], "the All-Star game is not a regular game")
    regular = [g for g in games if g["phase"] == "regular" and g["played"]]
    check(len(regular) == 240, len(regular))
    wins = Counter()
    for g in regular:
        wins[g["home"] if g["home_score"] > g["away_score"] else g["away"]] += 1
    for row in parse_standings(read_page(PREP / "standings.htm")):
        check(wins[row["team_name"]] == row["w"], f'{row["team_name"]}: schedule {wins[row["team_name"]]} vs standings {row["w"]}')
    home_wins = {g["home"]: 0 for g in regular}
    for g in regular:
        home_wins[g["home"]] += g["home_score"] > g["away_score"]
    check(home_wins["Portland"] == 15, "Portland is 15-0 at home, so @ must mark the home team")
    playoffs = [g for g in games if g["phase"] == "playoffs"]
    check(len(playoffs) == 8 and not any(g["played"] for g in playoffs), "first playoff round is unplayed")
    check(playoffs[0]["home"] == "Miami" and playoffs[0]["away"] == "Nashville", playoffs[0])
    check(len({(g["day"], g["slot"]) for g in games}) == len(games), "game ids must be unique")
    check(games[0]["day"] == 1 and games[-1]["day"] == 187, (games[0]["day"], games[-1]["day"]))


def test_leaders():
    categories = {c["key"]: c for c in parse_leaders(read_page(PREP / "leaders.htm"))}
    check(set(categories) == {"min", "pts", "reb", "ast", "stl", "blk", "tov", "fg_pct", "ft_pct", "tp_pct"}, sorted(categories))
    first = categories["pts"]["rows"][0]
    check((first["name"], first["fbpb_id"], first["team_name"], first["value"]) == ("Zahid Shafiq", "4016", "Orlando", 20.0), first)
    check(len(categories["pts"]["rows"]) == 25 and all(c["rows"] for c in categories.values()), "25 scorers listed")
    check([r["rank"] for r in categories["pts"]["rows"]] == list(range(1, 26)), "ranks run 1..25")
    teams = parse_team_leaders(read_page(PREP / "teamleaders.htm"))
    check(teams[0]["label"] == "Points" and teams[0]["rows"][0]["value"] == 53.2, teams[0]["rows"][0])


def test_roster_page():
    roster = parse_roster(read_page(PREP / "rosters" / "roster5.htm"))
    check((roster["team_name"], roster["w"], roster["l"]) == ("Portland", 28, 2), roster["team_name"])
    players = {p["name"]: p for p in roster["players"]}
    check(len(players) == 15, len(players))
    hall = players["Josh Hall"]
    check((hall["fbpb_id"], hall["number"], hall["pos"], hall["height"], hall["weight"]) == ("4051", 1, "PG", 74, 188), hall)
    check(hall["season"]["gp"] == 30 and hall["season"]["ast"] == 6.8 and hall["season"]["fgm"] == 73, hall["season"])
    check(hall["career"]["gp"] == 120 and hall["career"]["fgm"] == 294, hall["career"])
    check(hall["grades"]["hnd"] == "A+" and len(hall["pot_grades"]) == 12 and len(hall["grades"]) == 16, hall["grades"])
    check(hall["contract"] == [{"year": 2029, "salary": 1000000}], hall["contract"])
    for p in roster["players"]:
        s = p["season"]
        if s["gp"]:
            points = 2 * s["fgm"] + s["tpm"] + s["ftm"]
            check(abs(points / s["gp"] - s["pts"]) < 0.06, f'{p["name"]}: points do not add up ({points}/{s["gp"]} vs {s["pts"]})')
    check(roster["unavailable"] == [], "nobody is hurt")


def test_transactions():
    rows = parse_transactions(read_page(PREP / "transactions.htm"))
    kinds = Counter(r["kind"] for r in rows)
    check(kinds["sign"] == 121 and kinds["cut"] == 94 and kinds["re_sign"] == 104 and kinds["inactive"] == 120, kinds)
    check(kinds["activate"] == 23 and kinds["staff"] == 20 and kinds["other"] == 0, kinds)
    sign = next(r for r in rows if r["kind"] == "sign")
    check((sign["name"], sign["pos"], sign["salary"], sign["years"]) == ("Ferdinando Reali", "SG", 148462, 1), sign)


def test_awards_and_champions():
    awards = parse_season_awards(read_page(PREP / "seasonawards.htm"))
    mvp = next(a for a in awards if a["award"] == "Most Valuable Player")
    check((mvp["name"], mvp["pos"], mvp["fbpb_id"], mvp["ppg"]) == ("Zahid Shafiq", "C", "4016", 20.0), mvp)
    groups = Counter(a["group"] for a in awards)
    check(groups["all_league"] == 15 and groups["all_defense"] == 10 and groups["all_rookie"] == 10 and groups["staff"] == 1, groups)
    check(awards[0]["fbpb_id"] == "" and awards[0]["name"] == "Moses Dudley", "staff awards have no player id")
    weekly = {w["award"]: w for w in parse_weekly_awards(read_page(PREP / "awards.htm"))}
    check(len(weekly["Player of the Week"]["rows"]) == 24, len(weekly["Player of the Week"]["rows"]))
    champs = parse_champions(read_page(PREP / "champs.htm"))
    check(len(champs) == 4 and champs[0]["season"] == 2028 and champs[0]["champion"]["team_name"] == "Atlanta", champs[0])
    check(champs[0]["mvp"] == "Elijah Miller" and champs[0]["mvp_pos"] == "C", champs[0])


def test_playoff_bracket_agrees_with_champions():
    bracket = parse_playoffs(read_page(REHEARSAL / "playoffs.htm"))
    check(bracket["season"] == 2026 and [len(r["series"]) for r in bracket["rounds"]] == [4, 2, 1], bracket["rounds"])
    final = bracket["rounds"][-1]["series"][0]
    champion = parse_champions(read_page(REHEARSAL / "champs.htm"))[0]
    check(final["a"]["team_name"] == champion["champion"]["team_name"] == "Derricks", final)
    check((final["a"]["wins"], final["b"]["wins"]) == (champion["champion_wins"], champion["opponent_wins"]) == (2, 0), final)
    empty = parse_playoffs(read_page(PREP / "playoffs.htm"))
    check(empty["season"] == 2029 and len(empty["rounds"][0]["series"]) == 8, "unplayed first round lists eight series")


def test_section_splitter():
    parts = dict(sections(read_page(PREP / "rosters" / "roster5.htm").rows))
    check({"Roster", "Attributes", "Season Stats", "Career Shooting", "Contract", "Season Schedule"} <= set(parts), sorted(parts))


def run():
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        print(name)
        fn()
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    run()
