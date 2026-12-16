"""Review 2, finding 5: per-level counts are the stored truth, progress is derived from them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import postsim, traits  # noqa: E402


def line(**kw):
    base = {"min": 20, "pts": 8, "reb": 4, "ast": 2, "stl": 1, "blk": 0, "tov": 1, "pf": 1, "fgm": 3, "fga": 7,
            "tpm": 1, "tpa": 3, "ftm": 1, "fta": 2, "oreb": 1, "gs": 0}
    return dict(base, **kw)


def friend(**kw):
    return dict({"id": "p1", "name": "Tom Goldman", "friend": True, "status": "active", "level": "prep", "game_log": []}, **kw)


def prog(p, stat):
    return float(traits.progress(p)[stat])


def test_empty_first_look_then_playoffs_keeps_the_playoff_games():
    for prior in (False, True):
        p = friend()
        if prior:
            traits.settle(p, [], "s0")
        traits.settle(p, [line(pts=17, tpm=4, reb=10)], "s1", {"gp": 10, "pts": 100, "tpm": 5}, playoffs=True)
        assert p["tally"]["pts"] == 117 and p["tally"]["tpm"] == 9 and p["tally"]["dd"] == 1, (prior, p["tally"])
        assert p["tally"]["gp"] == 11


def test_old_tally_is_priced_at_the_level_it_was_earned():
    p = friend(level="college", tally={"tpm": 68}, history=[{"event": "moved", "season": 2025, "from": "prep", "to": "college"}])
    traits.settle(p, [], "s")
    assert abs(prog(p, "tpm") - 2.0) < 1e-9 and p["traits"]["sniper"]["tier"] == 1
    book = p["trait_book"]
    assert book["v"] == traits.BOOK_VERSION and book["old"] == {"tpm": 68} and book["est"], "estimate is on record"
    assert book["rest"]["n"]["tpm"] == 68 and book["rest"]["levels"] == ["prep", "college"], "undated, never guessed"


def test_old_tally_with_this_levels_totals_splits_by_level():
    p = friend(level="college", tally={"tpm": 118}, history=[{"event": "moved", "season": 2025, "from": "prep", "to": "college"}])
    traits.settle(p, [line(tpm=2)], "s9", {"gp": 20, "tpm": 50})
    book = p["trait_book"]["lv"]
    assert book["college"]["reg"]["tpm"] == 50 and p["trait_book"]["rest"]["n"]["tpm"] == 70
    assert abs(prog(p, "tpm") - (70 / 34 + 50 / 50)) < 1e-9


def test_preseason_games_in_the_log_never_count():
    p = friend(game_log=[line(pts=10, reb=10)] * 4)
    traits.settle(p, [], "pre", {"pts": 10}, counts=False)
    assert p["tally"]["dd"] == 0 and "double" not in p["traits"]
    q = friend(game_log=[line(pts=10, reb=10)] * 4)
    uni = {"players": {"p1": q}}
    sim = {"sim_id": "s1", "league_phases": {"prep": "regular"},
           "games": [{"league": "prep", "day": 1, "phase": "preseason"}, {"league": "prep", "day": 9, "phase": "regular"}]}
    postsim.step_traits(uni, sim, {"p1": [line(pts=10, reb=10, day=1), line(pts=3, day=9)]}, {}, {})
    assert q["tally"]["dd"] == 0 and q["tally"]["gp"] == 1, "a preseason day inside a regular sim is skipped"


def test_single_lines_reach_the_same_tier_as_one_bulk_import():
    for level in traits.UNITS:
        for stat in ("tpm", "pts", "reb", "ast", "stl", "blk"):
            p = friend(level=level)
            traits.settle(p, [], "s0")
            traits.settle(p, [dict(min=25, **{stat: 1})] * (traits.unit(level, stat) * 2), "s1")
            assert traits.tier_of(traits.progress(p)[stat]) == 1, (level, stat)
            tid = next(t for t, c in traits.CATALOG.items() if c["stat"] == stat)
            assert p["traits"][tid]["tier"] == 1, (level, stat)


def test_replay_of_an_old_sim_is_never_counted_again():
    for level in ("prep", "college", "pro"):
        p = friend(level=level)
        traits.settle(p, [], "zero", seq=0)
        for n in range(1, 10):
            traits.settle(p, [line(pts=10)], str(n), seq=n)
        traits.settle(p, [line(pts=10)], "1", seq=1)
        assert p["tally"]["pts"] == 90, (level, p["tally"]["pts"])
    p = friend()
    for n in range(40):
        traits.settle(p, [line(pts=10)], f"s{n}")
    traits.settle(p, [line(pts=10)], "s0")
    assert p["tally"]["pts"] == 400, "ids without a number are remembered for a long time"


def test_step_traits_passes_the_sim_number():
    p = friend()
    uni = {"players": {"p1": p}}
    for n in range(12):
        postsim.step_traits(uni, {"sim_id": f"s{n}", "sim_no_global": n, "league_phases": {"prep": "regular"}},
                            {"p1": [line(pts=10)]}, {}, {})
    postsim.step_traits(uni, {"sim_id": "s0", "sim_no_global": 0, "league_phases": {"prep": "regular"}},
                        {"p1": [line(pts=10)]}, {}, {})
    assert p["tally"]["pts"] == 120


def test_a_few_seconds_on_the_floor_still_count():
    p = friend()
    traits.settle(p, [line(min=0, played=True, pts=2), line(min=0, played=False, pts=0)], "s1")
    assert p["tally"]["gp"] == 1 and p["tally"]["pts"] == 2


def test_a_held_tier_is_never_lost_and_the_version_is_recorded():
    p = friend(level="pro", tally={"tpm": 10}, traits={"sniper": {"tier": 2, "sim": "old", "n": 0}})
    traits.settle(p, [], "s1", {"gp": 3, "tpm": 10})
    assert p["traits"]["sniper"]["tier"] == 2 and p["trait_book"]["v"] == traits.BOOK_VERSION
    row = {r["id"]: r for r in traits.public(p)["list"]}["sniper"]
    assert row["tier"] == 2 and row["se"] >= traits.STEPS[1]


def test_season_events_from_the_world_fill_a_first_look():
    p = friend(game_log=[line(pts=12, reb=11)])
    totals = {"gp": 30, "pts": 400, "reb": 200, "dd": 5, "stops": 3, "money": 9, "ev_gp": 30,
              "post": {"gp": 2, "pts": 30, "dd": 1}}
    traits.settle(p, [line(pts=12, reb=11)], "s1", totals)
    assert p["tally"]["dd"] == 6 and p["tally"]["money"] == 9 and p["tally"]["pts"] == 430
    assert not p["trait_book"].get("est"), "full history from the world is not an estimate"
    q = friend()
    traits.settle(q, [], "s1", dict(totals, gp=60))
    assert q["trait_book"]["est"], "half the career's events are missing, so it is an estimate"


def test_a_regular_baseline_is_not_double_counted_and_is_read_every_sim():
    p = friend()
    traits.settle(p, [line(pts=10)], "s1", {"gp": 5, "pts": 50}, seq=1)
    traits.settle(p, [line(pts=10)], "s2", {"gp": 6, "pts": 60}, seq=2)
    assert p["tally"]["pts"] == 60
    traits.settle(p, [line(pts=10)], "s4", {"gp": 8, "pts": 80}, seq=4)
    assert p["tally"]["pts"] == 80, "a missed sim heals from the world's totals"


def test_old_saves_and_missing_keys_never_crash():
    for p in ({}, {"level": "semi-pro"}, {"tally": None, "trait_book": None, "traits": None, "game_log": None},
              {"trait_book": {"v": 2, "lv": None}}, {"trait_book": {"lv": {"prep": {"reg": None}}}},
              {"tally": {"tpm": "x"}, "history": [None, {"event": "moved"}]}, {"tally_sims": None, "tally": {}}):
        traits.settle(p, [{"min": 10}], "s1", {"pts": 3, "post": None}, seq=1)
        traits.settle(p, [], "s2", counts=False)
        assert len(traits.public(p)["list"]) == len(traits.CATALOG)


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if failed else 0)
