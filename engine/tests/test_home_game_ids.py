"""Guest Home lines carry the day and game id of the game they came from."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv.export.build_home import friend_lines, top_performers  # noqa: E402
from test_polish2 import _Ctx  # noqa: E402


def _ctx():
    ctx = _Ctx()
    ctx.source.games[0].update(slot=2, home_score=70, away_score=60)
    ctx.source.standings, ctx.source.leaders, ctx.source.rosters = [], [], {}
    for side in ctx.source.boxes["b1"]["teams"]:
        for p in side["players"]:
            p["name"] = ctx.players[p["fbpb_id"]][0]["name"]
    return ctx


def test_friend_lines_carry_day_and_game():
    got = {e["name"]: e for e in friend_lines(_ctx())}
    assert (got["Game"]["day"], got["Game"]["g"]) == (3, "g_prep_3_2")
    assert (got["Bench"]["day"], got["Bench"]["g"]) == (3, "g_prep_3_2")
    assert "g" not in got["Idle"] and "day" not in got["Idle"]


def test_top_performers_carry_day_and_game():
    best = top_performers(_ctx())[0]
    assert (best["day"], best["g"]) == (3, "g_prep_3_2")


def test_top_performers_keep_their_own_league_day():
    from cv.export.build_home import build_home
    prep, college = _ctx(), _ctx()
    college.key, college.source.games[0]["day"] = "college", 5
    got = {(e["league"], e["day"]) for e in build_home([prep, college], 2030, 5, "x")["top_performers"]}
    assert got == {("prep", 3), ("college", 5)}, got


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
