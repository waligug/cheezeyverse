"""A move after the offseason's fan row was made: the row, last_total and the split all end at his real total, and the
move shows as its own source so the recap shows the loss."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import test_moves as tm  # noqa: E402
from cv.season import fans, moves  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.season.seats import league_teams  # noqa: E402


def open_row(p, total, split, sim_id="s9", sources=None):
    p["fans"], p["fan_split"] = total, dict(split)
    st = fans.state(p)
    st.update(pending=[dict(sim_id=sim_id, total=total, split=dict(split), sources=dict(sources or {}))],
              last_sim=sim_id, last_total=total)
    return st


def test_summer_then_move_keeps_the_log_on_his_total():
    p = {"fans": 1000, "fan_split": dict(home=200, local=600, national=200), "level": "college", "id": "z",
         "hometown": "CO", "name": "Cheezey Jr"}
    st = open_row(p, 1000, p["fan_split"])
    p["fans"] += 90
    fans.summer_fans({"fans_v2": True}, p, 90)
    lost = fans.on_team_change(p)
    row = st["pending"][-1]
    assert p["fans"] == fans.total(p["fan_split"]) == row["total"] == st["last_total"], (p, st)
    assert row["split"] == p["fan_split"]
    assert row["sources"]["summer"] == 90 and row["sources"]["move"] == -lost < 0, row["sources"]
    assert 1000 + sum(row["sources"].values()) == p["fans"], "the recap adds the sources: it shows the loss"


def test_the_transfer_ask_already_taken_is_logged_too():
    p = {"level": "prep", "id": "z", "hometown": None, "name": "Cheezey Jr"}
    st = open_row(p, 500, dict(home=0, local=400, national=100))
    p["fans"] = 450  # the site took the ask off his fans
    fans.on_team_change(p)
    row = st["pending"][-1]
    assert p["fans"] == row["total"] == st["last_total"] == fans.total(p["fan_split"])
    assert 500 + sum(row["sources"].values()) == p["fans"] and row["sources"]["other"] == -50, row["sources"]


def test_a_pushed_row_still_moves_last_total():
    p = {"level": "prep", "id": "z", "hometown": None, "name": "Cheezey Jr"}
    st = open_row(p, 500, dict(home=0, local=400, national=100))
    st["pending"] = []
    fans.on_team_change(p)
    assert st["last_total"] == p["fans"] == 200


def with_fans(uni, p):
    uni["fans_v2"] = True
    return open_row(p, 1000, dict(home=0, local=800, national=200), sim_id="s2026-offseason-1")


def test_full_offseason_transfer_ends_on_his_total():
    uni = tm.world()
    prep = league_teams(uni, "prep")
    p = tm.befriend(uni, prep[0], 40)
    tm.watched(p)
    tm.ask(uni, p, [prep[1]], pick=prep[1])
    with_fans(uni, p)
    uni["calendar"]["phase"] = "offseason"
    assert prog.run_offseason(uni, tm.CFG, save=lambda *a: None)["ok"]
    q = uni["players"][p["id"]]
    st, row = q["fan_state"], q["fan_state"]["pending"][-1]
    assert q["team"] == prep[1]
    assert q["fans"] == fans.total(q["fan_split"]) == row["total"] == st["last_total"] == 400, (q["fans"], row, st)
    assert row["sources"]["move"] == -600 and 1000 + sum(row["sources"].values()) == q["fans"], row["sources"]
    assert "fans_log" in uni["journal"]["offseason:2026"]


def test_pro_trade_ends_on_his_total():
    seed = next(f"s{n}" for n in range(60)
                if tm.rng_for(f"s{n}", "trade", 2026, tm.pro_case("t")[2]["id"]).random() < moves.TRADE_ODDS)
    uni, cfg, p, teams = tm.pro_case(seed)
    st = with_fans(uni, p)
    moves.step_trades(uni, cfg)
    assert p["team"] != uni["move_requests"][p["id"]]["from"]
    row = st["pending"][-1]
    assert p["fans"] == row["total"] == st["last_total"] == fans.total(p["fan_split"]) == 400
    assert row["sources"]["move"] == -600


def test_close_log_catches_anything_else():
    uni = {"fans_v2": True, "players": {}}
    p = {"id": "z", "friend": True, "status": "active", "level": "prep", "hometown": None, "name": "Cheezey Jr"}
    uni["players"]["z"] = p
    st = open_row(p, 300, dict(home=0, local=200, national=100))
    p["fans"] = 280
    before = copy.deepcopy(p)
    assert fans.close_log(uni) == {"fixed": ["z"]}
    row = st["pending"][-1]
    assert p["fans"] == row["total"] == st["last_total"] == fans.total(p["fan_split"]) == 280
    assert row["sources"]["other"] == -20
    assert fans.close_log(uni) == {"fixed": []} and before["fans"] == p["fans"], "runs twice the same"
    assert fans.close_log({"fans_v2": False, "players": {}}) == {}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
