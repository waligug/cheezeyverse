"""Rankings use raw ratios, per-game values come from totals, and display rounds once, halves up like the site."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.export.build_players import season_row  # noqa: E402
from cv.zengm import awards  # noqa: E402
from cv.zengm.source import per_game  # noqa: E402


def world(stats):
    return {"stats": stats, "players": {sid: {"pos": "G"} for sid in stats}, "teams": [{"id": "T1"}],
            "schedule": [], "results": {}}


def test_sixth_man_ranks_on_the_real_average():
    # 51 in 5 is 10.2 a game, 41 in 4 is 10.25. Both used to round to 10.2 and the lower id won the "tie".
    stats = {"1": {"gp": 5, "gs": 0, "pts": 51, "team": "T1"}, "2": {"gp": 4, "gs": 0, "pts": 41, "team": "T1"}}
    sixth = [a["sid"] for a in awards.season_awards(world(stats)) if a["award"] == "6th Man of the Year"]
    assert sixth == ["2"], sixth


def test_player_of_the_week_shows_halves_rounded_up():
    lines = [{"min": 30, "pts": p, "reb": r, "ast": 0, "stl": 0, "blk": 0} for p, r in ((10, 1), (11, 1), (10, 2), (10, 1))]
    w = {"schedule": [{"gid": n, "day": n + 1, "phase": "regular"} for n in range(4)], "players": {"7": {"pos": "G"}},
         "boxes": {str(n): {"teams": [{"players": [{"sid": "7", "line": lines[n]}]}]} for n in range(4)}}
    pow_ = awards.player_of_week(w, 1, 4)
    assert (pow_["ppg"], pow_["rpg"]) == (10.3, 1.3), pow_  # 41/4 and 5/4


def test_defensive_rebounds_come_from_totals():
    line = per_game({"gp": 4, "reb": 6, "oreb": 1})
    assert (line["reb"], line["oreb"], line["dreb"]) == (1.5, 0.3, 1.3), line  # not 1.5 - 0.3 = 1.2
    row = season_row(SimpleNamespace(season=2031, key="prep"), "T1", line)
    assert row["dreb"] == 1.3, row
    old = season_row(SimpleNamespace(season=2031, key="prep"), "T1", {"gp": 4, "reb": 1.5, "oreb": 0.3})
    assert old["dreb"] == 1.2, "an FBPB3 line has no totals: the best it can do"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("rounding ties ok")
