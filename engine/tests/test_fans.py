import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.adapters import fans_io  # noqa: E402
from cv.season import contracts, deals, fans, journal as jr, placement, points  # noqa: E402
from cv.store import MemoryGateway, rows  # noqa: E402

CALIB = json.loads((Path(__file__).resolve().parent / "fans_calibration.json").read_text(encoding="utf-8"))
GAMES_PER_SIM = {"prep": 2.5, "college": 2.5, "pro": 4.6}
SEASON_GAMES = {"prep": 30, "college": 30, "pro": 57}


def friend(level="prep", fans_now=0, hometown="CO", pid="p_1"):
    return {"id": pid, "db_id": "uuid-" + pid, "name": "Cheezey Jr", "friend": True, "status": "active", "level": level,
            "team": "T1", "fans": fans_now, "hometown": hometown, "pos": "SG", "ratings": {}, "game_log": []}


def uni_with(*players, on=True):
    return {"players": {p["id"]: p for p in players}, "teams": {"T2": {"name": "Ridge Rams"}}, "calendar": {"season": 2031},
            "deals": {}, "ledger": {}, "fans_v2": on}


def line(pts=0, mins=30, reb=3, ast=2, win=True, **kw):
    return dict(min=mins, pts=pts, reb=reb, ast=ast, stl=kw.get("stl", 1), blk=kw.get("blk", 0), win=win, opp="T2",
                tpm=kw.get("tpm", 0))


def sim(n, **kw):
    return dict({"sim_id": f"s{n}", "sim_no_global": n, "league_phases": {}, "highlights": []}, **kw)


def texts(row):
    return [m["text"] for m in row["moments"]]


def run_fans(uni, s, lines, flags=None):
    pid = next(iter(uni["players"]))
    return fans.step_fans(uni, s, {pid: lines}, {pid: flags or {}}, {"cards": {}})


def gain(level, lines, fans_now=0):
    p = friend(level, fans_now)
    u = uni_with(p)
    run_fans(u, sim(1), lines)
    return p["fans"] - fans_now, p


def test_big_night_beats_a_quiet_one_and_levels_scale():
    quiet, _ = gain("prep", [line(4, mins=12)])
    big, p = gain("prep", [line(41, reb=11)])
    assert big > 3 * quiet > 0
    assert "Dropped 41 on Ridge Rams" in texts(p["fan_state"]["pending"][0])
    by_level = [gain(level, [line(25)])[0] for level in ("prep", "college", "pro")]
    assert by_level[0] < by_level[1] < by_level[2]
    assert by_level[2] >= 10 * by_level[0]


def test_dnp_decay_hits_national_and_keeps_hometown():
    p = friend("college", 10_000)
    u = uni_with(p)
    run_fans(u, sim(1), [line(10)])
    start = dict(p["fan_split"])
    run_fans(u, sim(2), [line(0, mins=0), line(0, mins=0)])
    row = p["fan_state"]["pending"][-1]
    assert row["sources"]["decay"] < 0
    assert p["fan_split"]["home"] == start["home"]
    assert p["fan_split"]["national"] < start["national"] and p["fan_split"]["local"] < start["local"]
    lost_dnp = start["national"] - p["fan_split"]["national"]
    q = friend("college", 10_000)
    u2 = uni_with(q)
    run_fans(u2, sim(1), [line(10)])
    run_fans(u2, sim(2), [])
    assert 0 < q["fan_split"]["national"] < start["national"] and start["national"] - q["fan_split"]["national"] < lost_dnp


def test_hometown_is_sticky_over_a_long_quiet_stretch():
    p = friend("pro", 40_000)
    u = uni_with(p)
    run_fans(u, sim(1), [line(20)])
    home, national = p["fan_split"]["home"], p["fan_split"]["national"]
    for n in range(2, 14):
        run_fans(u, sim(n), [])
    assert p["fan_split"]["home"] == home
    assert p["fan_split"]["national"] < national * 0.85
    assert p["fans"] == fans.total(p["fan_split"])


def test_split_math():
    p = friend("prep", 1000)
    split = fans.seed_split(p)
    assert fans.total(split) == 1000 and split["local"] > split["home"] > split["national"]
    assert fans.take(split, 120) == 120 and split["national"] == 0 and fans.total(split) == 880
    nohome = friend("prep", 500, hometown=None)
    assert fans.seed_split(nohome)["home"] == 0 and fans.total(nohome["fan_split"]) == 500
    q = friend("college", 700)
    q["fan_split"] = {"home": 100, "local": 400, "national": 200}
    lost = fans.on_team_change(q)
    assert lost == 300 and q["fan_split"] == {"home": 100, "local": 0, "national": 300} and q["fans"] == 400



def test_team_change_after_a_transfer_ask_stays_in_sync():
    p = friend("college", 0)
    p["fan_split"] = {"home": 100, "local": 400, "national": 20}
    p["fans"] = 520 - 30
    lost = fans.on_team_change(p)
    assert p["fan_split"] == {"home": 100, "local": 0, "national": 98} and p["fans"] == 198 and lost == 292
    assert fans.total(p["fan_split"]) == p["fans"]


def test_a_real_transfer_moves_local_fans_only_with_the_flag_on():
    import test_moves as tm
    from cv.season import moves
    from cv.season.seats import league_teams
    out = {}
    for on in (False, True):
        uni = tm.world()
        uni["fans_v2"] = on
        prep = league_teams(uni, "prep")
        p = tm.befriend(uni, prep[0], 40)
        p.update(fans=470, fan_split={"home": 100, "local": 400, "national": 0})
        tm.watched(p, mpg=2.0, rank=12)
        tm.ask(uni, p, [prep[2]], pick=prep[2])
        moves.step_transfers(uni, tm.CFG)
        assert p["team"] == prep[2]
        out[on] = (p["fans"], dict(p["fan_split"]))
    assert out[False] == (470, {"home": 100, "local": 400, "national": 0}), "flag off leaves fans alone"
    assert out[True] == (192, {"home": 100, "local": 0, "national": 92})

def test_site_taking_fans_and_cards_line_up():
    p = friend("prep", 300)
    u = uni_with(p)
    run_fans(u, sim(1), [line(8)])
    p["fans"] -= 30
    u["deals"]["d1"] = {"player_id": p["id"], "card_id": "c1", "answer": "a", "resolved_sim_no": 2}
    p["fans"] += 25
    fans.step_fans(u, sim(2), {p["id"]: []}, {}, {"cards": {"c1": {"options": [{"id": "a", "effects": {"fans": 25}}]}}})
    row = p["fan_state"]["pending"][-1]
    assert row["sources"]["cards"] == 25 and row["sources"]["other"] == -30
    assert p["fans"] == fans.total(p["fan_split"]) == row["total"]


def test_step_fans_is_idempotent_and_deterministic():
    def once():
        p = friend("pro", 7_000)
        u = uni_with(p)
        s = sim(5, league_phases={"pro": "playoffs"}, playoff_wins={"T1": 4}, champion={})
        for _ in range(3):
            jr.run_step(u, "sim:s5", "fans", {}, lambda work: fans.step_fans(work, s, {"p_1": [line(31)]}, {}, {}),
                        lambda holder: None)
        fans.step_fans(u, s, {"p_1": [line(31)]}, {}, {})
        return u
    a, b = once(), once()
    assert a == b
    pend = a["players"]["p_1"]["fan_state"]["pending"]
    assert len(pend) == 1 and pend[0]["sources"]["playoffs"] > 0 and "Won a playoff series" in texts(pend[0])


def test_playoff_series_and_title_count_once():
    p = friend("prep", 0)
    p["level"] = "prep"
    u = uni_with(p)
    phases = {"prep": "playoffs"}
    run_fans(u, sim(1, league_phases=phases, playoff_wins={"T1": 2}), [line(10)])
    first = p["fan_state"]["pending"][-1]["sources"]["playoffs"]
    run_fans(u, sim(2, league_phases=phases, playoff_wins={"T1": 6}, champion={"prep": "T1"}), [line(10)])
    second = p["fan_state"]["pending"][-1]
    assert second["sources"]["playoffs"] > first > 0 and "Won the prep title" in texts(second)
    run_fans(u, sim(3, league_phases={"prep": "offseason"}, playoff_wins={"T1": 6}, champion={"prep": "T1"}), [])
    assert p["fan_state"]["pending"][-1]["sources"]["playoffs"] == 0


def test_milestones_fire_once():
    p = friend("college", 900)
    u = uni_with(p)
    run_fans(u, sim(1), [line(30), line(28)])
    assert p["fans"] >= 1000
    events = [e for e in u["events"] if e["type"] == "fan_milestone"]
    assert [e["payload"]["fans"] for e in events] == [1000]
    assert any(n["key"] == "fans:p_1:1000" for n in u["news"])
    p["fans"] -= 300
    run_fans(u, sim(2), [line(40)])
    assert len([e for e in u["events"] if e["type"] == "fan_milestone"]) == 1


def test_flag_off_is_a_no_op():
    p = friend("pro", 500)
    u = uni_with(p, on=False)
    before = copy.deepcopy(u)
    s = sim(1)
    assert fans.step_fans(u, s, {"p_1": [line(40)]}, {}, {}) == {}
    assert deals.step_brand_pay(u, s, {}, {}, {}) == {} and deals.step_brand_offers(u, s, {}, {}, {}) == {}
    assert u == before
    assert fans.contract_boost(u, dict(p, fans=10 ** 6)) == 1.0 and fans.college_extra(u, dict(p, level="prep", fans=10 ** 6)) == 0
    assert "fan_split" not in rows.player_update(dict(p, ratings={}, height=75))


def offered(p):
    return deals.open_deals(p, "offered")


def test_offers_pick_pay_and_expire():
    p = friend("prep", 600)
    p["game_log"] = [line(6 + i % 6, reb=2 + i % 5) for i in range(10)]
    u = uni_with(p)
    assert deals.step_brand_offers(u, sim(1), {}, {}, {}) == {"offers": 3}
    offers = offered(p)
    assert len({d["brand"] for d in offers}) == 3 and all(d["tier"] <= 2 for d in offers)
    assert all(d["goal"]["stat_check"]["value"] >= 1 and "{" not in d["goal"]["text"] for d in offers)
    assert deals.step_brand_offers(u, sim(2), {}, {}, {}) == {"offers": 0}, "one batch at a time"
    pick = offers[0]
    pick["db_status"] = "active"
    paid = deals.step_brand_pay(u, sim(2), {"p_1": [line(30, reb=12, stl=3, ast=6)]}, {}, {})
    assert paid["entries"] >= 1
    entries = [e for e in u["ledger"].values() if e["reason"].startswith("brand_")]
    assert sum(e["amount"] for e in entries) <= deals.rules({})["pay_cap"]["prep"]
    assert rows.ledger_row("x", entries[0])["reason"] in ("brand_deal", "brand_bonus")
    assert pick["status"] == "active" and pick["sims_left"] == pick["sims"] - 1
    assert [e["type"] for e in u["events"]].count("brand_deal_signed") == 1
    deals.step_brand_pay(u, sim(2), {"p_1": []}, {}, {})
    assert pick["sims_left"] == pick["sims"] - 1, "a sim pays once"
    deals.step_brand_pay(u, sim(3), {"p_1": []}, {}, {})
    assert all(d["status"] == "expired" for d in offers[1:])
    for n in range(4, 4 + pick["sims"]):
        deals.step_brand_pay(u, sim(n), {"p_1": []}, {}, {})
    assert pick["status"] == "done" and pick["paid"] >= pick["sims"] * min(pick["pay"], 2) - 2


def test_pro_holds_two_and_a_drop_ends_it():
    p = friend("pro", 60_000)
    u = uni_with(p)
    deals.step_brand_offers(u, sim(1), {}, {}, {})
    first, second, third = offered(p)
    first["db_status"] = second["db_status"] = "active"
    third["db_status"] = "passed"
    deals.step_brand_pay(u, sim(2), {"p_1": [line(30)]}, {}, {})
    assert len(deals.open_deals(p, "active")) == 2 and third["status"] == "passed"
    brand_pay = sum(e["amount"] for e in u["ledger"].values() if e["reason"].startswith("brand"))
    assert 0 < brand_pay <= deals.rules({})["pay_cap"]["pro"]
    fans.step_fans(u, sim(2), {"p_1": [line(30)]}, {}, {})
    assert p["fan_state"]["pending"][-1]["sources"]["deals"] > 0
    first["db_status"] = "dropped"
    deals.step_brand_pay(u, sim(3), {"p_1": []}, {}, {})
    assert first["status"] == "dropped" and len(deals.open_deals(p, "active")) == 1


def test_no_offers_below_the_first_tier():
    p = friend("college", 900)
    u = uni_with(p)
    assert deals.step_brand_offers(u, sim(1), {}, {}, {}) == {"offers": 0}


def test_economy_bounds():
    cat = deals.load_catalog()
    rule = cat["rules"]
    for level in fans.LEVELS:
        cap = rule["pay_cap"][level]
        assert cap <= 0.27 * deals.TYPICAL_GAME_PAY, (level, cap)
        here = [b for b in cat["brands"] if b["level"] == level]
        assert {b["tier"] for b in here} == {1, 2, 3}
        for b in here:
            assert 0.06 * deals.TYPICAL_GAME_PAY <= b["pay"] <= cap and b["pay"] + b["goal"]["bonus"] <= cap + 1
        exposure = max(b["exposure"] for b in here)
        assert exposure < fans.SCALE[level] * fans.PER_GAME * GAMES_PER_SIM[level], "a deal is a bump, not a career"


def test_contract_and_college_pull_are_small_and_bounded():
    u = uni_with(friend("pro"))
    assert fans.contract_boost(u, dict(friend("pro"), fans=5_000)) == 1.0
    boosts = [fans.contract_boost(u, dict(friend("pro"), fans=n)) for n in (10_000, 50_000, 200_000, 10 ** 8)]
    assert boosts == sorted(boosts) and boosts[0] > 1.0 and max(boosts) == 1.05
    assert fans.contract_boost(u, dict(friend("college"), fans=10 ** 6)) == 1.0
    assert fans.college_extra(u, dict(friend("prep"), fans=1_300)) == 1
    assert fans.college_extra(u, dict(friend("prep"), fans=900)) == 0


def test_contract_offers_with_fan_pull():
    import test_contracts as tc
    from cv.season import progression as prog
    from cv.season.seats import season_of
    results = {}
    for on in (False, True):
        uni, cfg = tc.fresh(), prog.ProgressionConfig(contracts=True, seed="t")
        season = season_of(uni)
        p = next(x for _, x in sorted(uni["players"].items()) if x["level"] == "pro" and x["status"] == "active")
        p.update(friend=True, fans=250_000, contract=[{"year": season, "salary": contracts.MIN_SALARY}])
        uni["fans_v2"] = on
        contracts.make_offers(uni, cfg)
        results[on] = {o["team"]: o["salary"] for o in uni["contract_offers"][p["id"]]["options"]}
    assert set(results[True]) == set(results[False])
    for team, base in results[False].items():
        assert base <= results[True][team] <= contracts.money(base * 1.05) + 50_000


def test_college_extra_offer():
    import test_contracts as tc
    from cv.season import progression as prog
    from cv.season.seats import Seats
    counts = {}
    for on in (False, True):
        uni, cfg = tc.fresh(), prog.ProgressionConfig(seed="t")
        p = next(x for _, x in sorted(uni["players"].items()) if x["level"] == "prep" and x["status"] == "active")
        p.update(friend=True, fans=2_000, class_year=4)
        uni["fans_v2"] = on
        placement.make_college_offers(uni, cfg, Seats(uni, cfg))
        counts[on] = len(uni["offers"][p["id"]]["options"])
    assert counts == {False: placement.OFFER_COUNT, True: placement.OFFER_COUNT + 1}


def season(level, kind):
    """One regular season from real ZenGM box lines (fans_calibration.json), sims of a couple of games, plus a few
    quiet playoff and offseason sims for a team that does not go deep."""
    lines = CALIB["levels"][level][kind]
    p = friend(level, 0)
    u = uni_with(p)
    games, n, at = SEASON_GAMES[level], 0, 0
    while at < games:
        take = int(GAMES_PER_SIM[level] + (0.5 if n % 2 else 0))
        chunk = [dict(lines[(at + i) % len(lines)], win=(at + i) % 2 == 0, opp="T2") for i in range(min(take, games - at))]
        at += len(chunk)
        n += 1
        run_fans(u, sim(n), chunk, {"player_of_week": kind == "star" and n % 6 == 0})
    for _ in range(4):
        n += 1
        run_fans(u, sim(n), [])
    return p["fans"]


def test_season_ballparks():
    got = {(lv, k): season(lv, k) for lv in fans.LEVELS for k in ("bench", "starter", "star")}
    print("season fans", {f"{lv}/{k}": v for (lv, k), v in got.items()})
    assert 100 <= got["prep", "bench"] < got["prep", "starter"] <= 900
    assert 700 <= got["prep", "star"] <= 2_500
    assert 1_500 <= got["college", "starter"] < got["college", "star"] <= 9_000
    assert got["college", "star"] >= 2_500
    assert got["pro", "bench"] < got["pro", "starter"] < got["pro", "star"]
    assert 15_000 <= got["pro", "star"] <= 90_000


def test_soft_cap_keeps_prep_small():
    p = friend("prep", 0)
    u = uni_with(p)
    for n in range(1, 60):
        run_fans(u, sim(n), [line(26, reb=8), line(31, reb=10)])
    assert p["fans"] < 6_000


def test_io_pushes_log_and_offers_and_pulls_picks():
    class Hub:
        pass
    hub = Hub()
    hub.gateway = MemoryGateway([])
    hub.gateway.set_setting("fans_v2_enabled", True)
    p = friend("prep", 700)
    hub.uni = uni_with(p, on=False)
    hub.uni["db"] = {"sims": {"s1": 41}}
    fans_io.pull(hub)
    assert hub.uni["fans_v2"] is True
    run_fans(hub.uni, sim(1), [line(12)])
    deals.step_brand_offers(hub.uni, sim(1), {}, {}, {})
    fans_io.push(hub, 41)
    log = hub.gateway.fan_log[(p["db_id"], 41)]
    assert log["total"] == p["fans"] and set(log["sources"]) >= set(fans.SOURCES)
    assert p["fan_state"]["pending"] == [] and len(hub.gateway.brand_deals) == 3
    row = next(iter(hub.gateway.brand_deals.values()))
    assert row["status"] == "offered" and row["expires_seq"] == 3 and row["player_id"] == p["db_id"]
    row["status"] = "active"
    fans_io.pull(hub)
    deals.step_brand_pay(hub.uni, sim(2), {"p_1": []}, {}, {})
    fans_io.push(hub, 42)
    assert row["status"] == "active" and row["sims_left"] == row["sims"] - 1
    hub.gateway.set_setting("fans_v2_enabled", False)
    fans_io.pull(hub)
    assert hub.uni["fans_v2"] is False


def test_points_entries_are_ledger_safe():
    entry = points.make_entry("s1", "p_1", "brand_deal:gooch_pizza", 1)
    assert entry["key"] == "s1:p_1:brand_deal:gooch_pizza"


def cameo(win=True, pts=0, reb=0, ast=0, stl=0, blk=0):
    return dict(min=0, played=True, pts=pts, reb=reb, ast=ast, stl=stl, blk=blk, win=win, opp="T2")


def test_cameo_in_win_and_loss():
    expected = {"prep": (2, 3), "college": (7, 11), "pro": (32, 48)}
    for level, (loss_exp, win_exp) in expected.items():
        got_loss, p_loss = gain(level, [cameo(win=False)])
        got_win, p_win = gain(level, [cameo(win=True)])
        assert got_loss == loss_exp and p_loss["fan_state"]["pending"][-1]["sources"]["wins"] == 0, (level, got_loss)
        assert got_win == win_exp and p_win["fan_state"]["pending"][-1]["sources"]["wins"] == win_exp - loss_exp
        assert p_loss["fan_state"]["pending"][-1]["sources"]["decay"] == 0
        assert p_win["fan_state"]["pending"][-1]["sources"]["decay"] == 0
    # Cameo with existing fans takes no DNP decay; real stats in a cameo still count.
    p = friend("college", 10_000)
    u = uni_with(p)
    run_fans(u, sim(1), [line(10)])
    before = p["fans"]
    run_fans(u, sim(2), [cameo(win=False)])
    row = p["fan_state"]["pending"][-1]
    assert row["sources"]["decay"] == 0 and p["fans"] > before
    with_stats, _ = gain("college", [cameo(win=False, pts=2, reb=1)])
    assert with_stats == round((fans.PER_GAME * 0.3 + 2 * fans.PER_POINT + fans.PER_STOCK) * fans.SCALE["college"])


def test_real_dnp_with_played_false_still_decays():
    p = friend("college", 10_000)
    u = uni_with(p)
    run_fans(u, sim(1), [line(10)])
    start = dict(p["fan_split"])
    dnp = dict(min=0, played=False, pts=0, reb=0, ast=0, stl=0, blk=0, win=True, opp="T2")
    run_fans(u, sim(2), [dnp])
    row = p["fan_state"]["pending"][-1]
    assert row["sources"]["games"] == 0 and row["sources"]["wins"] == 0 and row["sources"]["decay"] < 0
    assert p["fan_split"]["home"] == start["home"]
    assert p["fan_split"]["local"] < start["local"] and p["fan_split"]["national"] < start["national"]


def test_one_minute_and_normal_lines_unchanged():
    def before_gains(level, row):
        mins = row.get("min", 0) or 0
        if mins <= 0:
            return 0.0, 0.0, 0.0
        wins = float(fans.WIN) if row.get("win") else 0.0
        share = min(1.0, mins / fans.STARTER_MIN.get(level, 24))
        base = fans.PER_GAME * (0.3 + 0.7 * share) + fans.PER_POINT * row.get("pts", 0)
        base += fans.PER_STOCK * sum(row.get(k, 0) for k in ("reb", "ast", "stl", "blk"))
        dd = fans.doubles(row)
        spot = float(fans.big_night(row.get("pts", 0)) + (fans.TRIPLE_DOUBLE if dd >= 3 else fans.DOUBLE_DOUBLE if dd == 2 else 0))
        return base, spot, wins

    for level in fans.LEVELS:
        cases = [
            dict(min=1, pts=0, reb=0, ast=0, stl=0, blk=0, opp="T2"),
            dict(min=12, pts=4, reb=2, ast=1, stl=0, blk=0, opp="T2"),
            dict(min=fans.STARTER_MIN[level], pts=12, reb=3, ast=2, stl=1, blk=0, opp="T2"),
            dict(min=36, pts=34, reb=11, ast=10, stl=2, blk=1, opp="T2"),
        ]
        for base_case in cases:
            for win in (False, True):
                old_line = dict(base_case, win=win)
                new_line = dict(old_line, played=True)
                exp = before_gains(level, old_line)
                for row in (old_line, new_line):
                    got_b, got_s, got_w, _ = fans.game_gains(friend(level), [row])
                    assert (got_b, got_s, got_w) == exp, (level, row, (got_b, got_s, got_w), exp)
                g_old, _ = gain(level, [old_line])
                g_new, _ = gain(level, [new_line])
                k = fans.SCALE[level]
                assert g_old == g_new == round((exp[0] + exp[1]) * k) + round(exp[2] * k)


def test_old_lines_without_played_flag_behave_as_before():
    for old_dnp in (dict(min=0, pts=0, reb=0, ast=0, stl=0, blk=0, win=True, opp="T2"), dict(pts=0, win=True, opp="T2")):
        p = friend("college", 10_000)
        u = uni_with(p)
        run_fans(u, sim(1), [line(10)])
        run_fans(u, sim(2), [old_dnp])
        row = p["fan_state"]["pending"][-1]
        assert row["sources"]["games"] == 0 and row["sources"]["wins"] == 0 and row["sources"]["decay"] < 0
    old_played = dict(min=1, pts=0, reb=0, ast=0, stl=0, blk=0, win=True, opp="T2")
    assert gain("pro", [old_played])[0] == gain("pro", [dict(old_played, played=True)])[0]


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
