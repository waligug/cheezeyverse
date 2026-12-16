"""Review 6, finding 7: "played" means one thing everywhere. A few seconds on the floor round to 0 minutes but are a
game; a DNP is not. Minutes stay a number where the maths needs them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cv.adapters import announce, ingest  # noqa: E402
from cv.season import challenges, moments, postsim, trust  # noqa: E402
from cv.zengm import awards, extras  # noqa: E402
from cv.zengm.sim import line_of  # noqa: E402


def short(**kw):
    return dict(line_of(dict(min=0.4, stl=1, drb=1, pts=3)), win=True, day=30, team="WET", opp="AAA", **kw)


def dnp(**kw):
    return dict(line_of(dict(min=0)), win=True, day=31, team="WET", opp="AAA", **kw)


def test_the_flag_decides():
    assert short()["min"] == 0 and challenges.on_floor(short())
    assert not challenges.on_floor(dnp())
    assert challenges.on_floor({"pts": 4}), "an old line with no minutes and no flag still counts"


def test_trust():
    s, d = short(), dnp()
    assert trust.played([s, d]) == [s]
    assert trust.total_odds([s], "stl", 1) == {1: 1.0}
    assert trust.total_odds([d], "stl", 1) == {0: 1.0}
    assert trust.peer_scores([s, d]) == [trust.game_score(s)]
    me = dict(short(), min=2)
    assert trust.peer_sample({"x": [s, d]}, [me])["scores"] == [round(trust.game_score(s), 1)]
    ask = {"kind": "game", "stat": "stl", "op": ">=", "value": 1, "games": 1}
    assert trust.judge_ask(ask, [s], None)[0] is True
    assert trust.judge_ask(ask, [d], None)[0] is None


def test_moments_postsim_awards_and_grades():
    s, d = short(), dnp()
    assert moments.average([s, d], "stl") == 1.0
    p = {}
    postsim.track_workload(p, 2030, [s, d])
    assert p["workload"]["2030"]["gp"] == 1
    assert awards._sum_lines([s, d])["gp"] == 1
    assert extras.grade(s) != "" and extras.grade(d) == ""


def test_ingest_peers():
    s, d = short(), dnp()
    near = ingest.peer_lines({"x": [s, d]}, [dict(short(), min=2)])
    assert len(near) == 1 and near[0]["stl"] == 1


def test_career_high_from_a_short_appearance():
    friend = {"id": "p1", "name": "Gravy Jones", "team": "WET", "career": {}}
    uni = {"players": {"p1": friend}, "teams": {"WET": {"id": "WET", "name": "Wet"}, "AAA": {"id": "AAA"}}}
    sim = {"boxes": {"p1": [short(), dnp()]}, "flags": {"p1": {"career_high": 2}}}
    announce.milestones(uni, type("Step", (), {"key": "s9"})(), sim)
    assert [e["payload"]["value"] for e in uni.get("events", []) if e["payload"]["kind"] == "career_high"] == [3]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
