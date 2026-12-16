"""Polish round 2: award totals skip non-stat flags, coach asks only for teams that still play."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv.zengm import awards  # noqa: E402


def _line(pts, **extra):
    return {"min": 30, "pts": pts, "fgm": 4, "fga": 8, "ftm": 2, "fta": 2, "reb": 5, "ast": 3, "stl": 1, "blk": 0,
            "tov": 2, "gs": 1, "played": True, **extra}


def test_sum_lines_skips_flags():
    t = awards._sum_lines([_line(10), _line(20, injury="Sprained ankle"), {"min": 0, "pts": 0, "played": False}])
    assert t["gp"] == 2 and t["pts"] == 30 and t["reb"] == 10
    for k in ("played", "injury", "gs"):
        assert k not in t, (k, t)


class _Src:
    def __init__(self):
        self.games = [{"day": 3, "slot": 1, "played": True, "phase": "regular", "box": "b1", "home": "AAA", "away": "BBB"}]
        self.boxes = {"b1": {"teams": [
            {"name": "A", "players": [{"fbpb_id": 1, "min": 30, "pts": 20, "reb": 4, "ast": 6}, {"fbpb_id": 2, "min": 0, "pts": 0, "reb": 0, "ast": 0}]},
            {"name": "B", "players": []}]}}


class _Ctx:
    key = "prep"

    def __init__(self):
        self.source = _Src()
        season = {"gp": 4, "pts": 11.25, "reb": 3.0, "ast": 2.5}
        self.players = {1: ({"name": "Game", "season": season}, None, {"id": "AAA"}),
                        2: ({"name": "Bench", "season": season}, None, {"id": "AAA"}),
                        3: ({"name": "Idle", "season": season}, None, {"id": "CCC"}),
                        4: ({"name": "Fresh", "season": {"gp": 0}}, None, {"id": "CCC"})}

    def is_friend(self, fid):
        return True

    def team_id(self, name):
        return {"A": "AAA", "B": "BBB"}[name]

    def player_id(self, fid, name):
        return "p_" + name.lower()


def test_home_friend_lines_carry_window():
    from cv.export.build_home import friend_lines
    got = {e["name"]: e for e in friend_lines(_Ctx())}
    assert got["Game"]["window"] == "last_game" and got["Game"]["line"] == "20 pts, 4 reb, 6 ast"
    assert got["Bench"]["window"] == "last_game" and got["Bench"].get("dnp")
    assert got["Idle"]["window"] == "season" and got["Idle"]["line"].startswith("11.2 pts")
    assert got["Fresh"]["window"] == "season"


def _src(rounds=None, regular_left=0, teams=10):
    from types import SimpleNamespace
    games = [{"phase": "regular", "played": True}] * 3 + [{"phase": "regular", "played": False}] * regular_left
    standings = [{"team_name": f"T{i}", "team_ref": ""} for i in range(teams)]
    return SimpleNamespace(playoffs={"rounds": rounds or []}, games=games, standings=standings)


def _series(a, aw, b, bw):
    return {"a": {"team_name": a, "team_ref": "", "wins": aw}, "b": {"team_name": b, "team_ref": "", "wins": bw}}


def test_feed_tells_who_is_still_alive():
    from cv.adapters.feed import playoff_alive
    tid = lambda name, ref="": name
    assert playoff_alive(_src(regular_left=2), "prep", tid) is None, "regular season still going: cannot tell"
    assert playoff_alive(_src(), "prep", tid) == {f"T{i}" for i in range(8)}, "season over, no bracket yet: the top 8 go"
    first = {"name": "Quarterfinals", "series": [_series("T0", 2, "T7", 0), _series("T3", 1, "T4", 1)]}
    assert playoff_alive(_src([first]), "prep", tid) == {"T0", "T3", "T4"}, "prep series are best of 3"
    final = {"name": "Finals", "series": [_series("T0", 2, "T3", 1)]}
    assert playoff_alive(_src([first, first, final]), "prep", tid) == set()
    weird = {"name": "Quarterfinals", "series": [_series("T0", 4, "T7", 0)]}
    assert playoff_alive(_src([weird]), "prep", tid) is None, "wins that do not fit the rules: do not guess"


def test_no_game_ask_for_a_team_with_no_playoff_games_ahead():
    import test_cleanup_round as cr
    nxt = cr.rec(prep="playoffs")
    last_regular = {"league_phases": {"prep": "regular"}, "playoff_alive": {"prep": ["AAA", "BBB"]}}
    ahead, ask = cr.asked(last_regular, nxt)
    assert ahead == 0 and ask["kind"] == "practice", "missed the playoffs"
    assert cr.asked(dict(last_regular, playoff_alive={"prep": ["WET", "AAA"]}), nxt)[0] == 3, "made it"
    knocked = {"home": "WET", "away": "AAA", "phase": "playoffs", "league": "prep", "day": 41}
    assert cr.asked({"league_phases": {"prep": "playoffs"}, "games": [knocked], "playoff_alive": {"prep": ["AAA"]}}, nxt)[0] == 0
    assert cr.asked({"league_phases": {"prep": "playoffs"}, "games": [knocked]}, nxt)[0] == 3, "old saves have no key"
    assert cr.asked(dict(last_regular, playoff_alive={"prep": ["AAA"]}), cr.rec(prep="regular"))[0] == 3


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
