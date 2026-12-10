import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rfakes  # noqa: E402
from cv.adapters.bootstrap import new_universe  # noqa: E402
from cv.season import contracts as money  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.season.seats import league_teams  # noqa: E402


def fresh():
    return new_universe(rfakes.make_config(CV_ENGINE="zengm"), seed="t")


def offseason(uni, cfg):
    uni["calendar"]["phase"] = "offseason"
    for i, team in enumerate(sorted(uni["teams"])):
        uni["teams"][team]["wins"], uni["teams"][team]["losses"] = i % 20, 20 - i % 20
    prog.run_offseason(uni, cfg, save=lambda *a: None)
    uni["calendar"]["season"] += 1
    uni["calendar"]["phase"] = "preseason"


def roster(uni, tid):
    return [p for p in uni["players"].values() if p.get("team") == tid and p["status"] == "active"]


def test_new_universe_pays_every_pro_near_the_cap():
    uni = fresh()
    season = uni["calendar"]["season"]
    for tid in league_teams(uni, "pro"):
        assert all(money.salary_in(p, season) >= money.MIN_SALARY for p in roster(uni, tid))
        assert money.payroll(roster(uni, tid), season) <= money.CAP * money.CAP_HOLD * 1.03
    assert money.contract_audit(uni) == []
    assert not any(p.get("contract") for p in uni["players"].values() if p["level"] != "pro")


def test_rookie_scale_falls_with_the_pick():
    first, late, second = (money.rookie_deal(2030, n, 20) for n in (1, 20, 21))
    assert first[0]["salary"] == money.money(money.ROOKIE_TOP) and len(first) == 4
    assert first[0]["salary"] > late[0]["salary"] > second[0]["salary"] and len(second) == 2


def test_market_value_rewards_overall_and_fades_with_age():
    young = {"age": 25, "ratings": {k: 75 for k in "abcdefghijklmnop"}}
    old = dict(young, age=34)
    bench = dict(young, ratings={k: 50 for k in "abcdefghijklmnop"})
    assert money.market_value(young) > money.market_value(old) > money.market_value(bench) == money.MIN_SALARY


def test_offseasons_keep_everyone_paid_and_rookies_on_scale():
    uni, cfg = fresh(), prog.ProgressionConfig(contracts=True, seed="t")
    for _ in range(4):
        offseason(uni, cfg)
        season = uni["calendar"]["season"]
        assert money.contract_audit(uni) == [], money.contract_audit(uni)
        picks = uni["draft"][str(season - 1)]
        if picks:
            top = uni["players"][picks[0]["player"]]
            assert money.salary_in(top, season) >= money.money(money.ROOKIE_LATE)


def test_friend_gets_offers_and_takes_the_pick():
    uni, cfg = fresh(), prog.ProgressionConfig(contracts=True, seed="t")
    season = uni["calendar"]["season"]
    friend = next(p for p in uni["players"].values() if p["level"] == "pro" and p["status"] == "active")
    friend["friend"] = True
    friend["contract"] = money.deal(season, 2_000_000, 1)
    made = money.make_offers(uni, cfg)
    book = uni["contract_offers"][friend["id"]]
    assert made == [friend["id"]] and 1 <= len(book["options"]) <= money.OFFERS
    assert any(o["team"] == friend["team"] for o in book["options"])
    choice = min(book["options"], key=lambda o: o["salary"])
    book["pick"] = choice["team"]
    out = money.free_agency(uni, cfg)
    assert friend["id"] in out["friends"] and friend["team"] == choice["team"]
    assert money.salary_in(friend, season + 1) == money.money(choice["salary"])


def test_fbpb3_mode_leaves_contracts_alone():
    uni, cfg = fresh(), prog.ProgressionConfig(seed="t")
    for p in uni["players"].values():
        p.pop("contract", None)
    offseason(uni, cfg)
    assert not any(p.get("contract") for p in uni["players"].values())


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
