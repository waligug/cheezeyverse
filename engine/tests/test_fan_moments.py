"""Fan moments name their game (box score id and day) so the site can link them, and preseason games are marked.
Per-game averages round halves up, the way the site does."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_fans import friend, line, run_fans, sim, uni_with  # noqa: E402
from cv.export.build_players import career_from_seasons, per_game as page_per_game  # noqa: E402
from cv.zengm.source import per_game  # noqa: E402


def games(phase="regular"):
    return [{"id": "g_prep_12_3", "league": "prep", "day": 12, "home": "T1", "away": "T2", "phase": phase},
            {"id": "g_prep_12_4", "league": "prep", "day": 12, "home": "T3", "away": "T4", "phase": phase}]


def moments(phase, lines, league_phases=None):
    p = friend("prep")
    run_fans(uni_with(p), sim(1, games=games(phase), league_phases=league_phases or {"prep": phase}), lines)
    return p["fan_state"]["pending"][0]["moments"]


def test_a_game_moment_names_its_game_and_day():
    got = moments("regular", [dict(line(41), day=12, team="T1")])
    assert got == [{"text": "Dropped 41 on Ridge Rams", "g": "g_prep_12_3", "day": 12}], got


def test_preseason_moments_stay_and_are_marked():
    got = moments("preseason", [dict(line(15, reb=10, ast=10), day=12, team="T1")])
    assert got == [{"text": "Triple-double against Ridge Rams", "g": "g_prep_12_3", "day": 12, "pre": True}], got
    unmatched = moments("preseason", [dict(line(33), day=99, team="T1")])
    assert unmatched == [{"text": "Dropped 33 on Ridge Rams", "g": None, "day": 99, "pre": True}], unmatched


def test_other_moments_are_text_objects():
    p = friend("prep")
    run_fans(uni_with(p), sim(1), [line(5)], {"player_of_week": True})
    assert {"text": "Player of the Week"} in p["fan_state"]["pending"][0]["moments"]


def test_per_game_rounds_halves_up():
    assert per_game({"gp": 24, "pts": 150, "reb": 30, "min": 6})["pts"] == 6.3  # 6.25: the Stats page says 6.3
    assert per_game({"gp": 4, "reb": 5, "ast": 7})["reb"] == 1.3 and per_game({"gp": 4, "ast": 7})["ast"] == 1.8
    assert page_per_game(150, 24) == 6.3
    seasons = [{"gp": 24, "pts": 6.25, "reb": 1.25, "ast": 0.0}]
    assert career_from_seasons(seasons, {"gp": 0})["pts"] == 6.3


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("fan moments ok")
