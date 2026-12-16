import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import postsim, traits  # noqa: E402
from cv.zengm import extras  # noqa: E402


def line(**kw):
    base = {"min": 20, "pts": 8, "reb": 4, "ast": 2, "stl": 1, "blk": 0, "tov": 1, "pf": 1, "fgm": 3, "fga": 7,
            "tpm": 1, "tpa": 3, "ftm": 1, "fta": 2, "oreb": 1, "gs": 0}
    return dict(base, **kw)


def friend(**kw):
    return dict({"id": "p1", "name": "Tom Goldman", "friend": True, "status": "active", "level": "prep", "game_log": []}, **kw)


def test_first_look_starts_from_the_sims_own_totals():
    p = friend(game_log=[line(pts=12, reb=11), line(fgm=4, fga=6)])
    fresh = traits.settle(p, [line(stl=2)], "s1", {"gp": 30, "min": 618, "pts": 620, "tpm": 13, "reb": 42, "stl": 11, "team": "FLE"})
    assert p["tally"]["pts"] == 620 and p["tally"]["gp"] == 30, "totals already hold this sim's games"
    assert p["tally"]["dd"] == 0 and p["tally"]["money"] == 0 and p["tally"]["stops"] == 1, "the undated log is never read"
    assert [t["id"] for t in fresh] == ["bucket"] and fresh[0]["label"] == "Bronze" and fresh[0]["count"] == 620
    assert p["trait_book"]["lv"]["prep"]["reg"]["pts"] == 620
    traits.settle(p, [line(pts=10), line(min=0, pts=0)], "s2")
    assert p["tally"]["pts"] == 630 and p["tally"]["gp"] == 31 and p["traits_new"] == []


def test_no_totals_counts_only_what_he_played():
    p = friend()
    traits.settle(p, [line(tpm=3), line(min=0, tpm=9)], "s1")
    assert p["tally"]["tpm"] == 3 and p["tally"]["gp"] == 1 and p["traits"] == {}
    assert abs(p["trait_prog"]["tpm"] - 3 / traits.UNITS["prep"]["tpm"]) < 1e-3


def test_empty_first_look_takes_real_totals_later_and_never_lowers():
    p = friend()
    traits.settle(p, [], "s1")
    assert p["tally"]["pts"] == 0
    traits.settle(p, [line(pts=10)], "s2", {"gp": 20, "pts": 210, "tpm": 30})
    assert p["tally"]["pts"] == 210 and p["tally"]["tpm"] == 30
    assert abs(p["trait_prog"]["pts"] - 210 / traits.UNITS["prep"]["pts"]) < 1e-3
    traits.settle(p, [line(pts=10)], "s3", {"gp": 1, "pts": 5})
    assert p["tally"]["pts"] == 220, "once based, totals are not read again"
    old = friend(tally={"pts": 300, "gp": 25})
    traits.settle(old, [], "s1", {"gp": 20, "pts": 250})
    assert old["tally"]["pts"] == 300 and old["tally"]["gp"] == 25, "a count never goes down"


def test_first_look_in_the_playoffs_adds_playoff_lines_to_regular_totals():
    p = friend()
    traits.settle(p, [line(pts=17, tpm=4, reb=10)], "s1", {"gp": 10, "pts": 100, "tpm": 5}, playoffs=True)
    assert p["tally"]["pts"] == 117 and p["tally"]["tpm"] == 9 and p["tally"]["gp"] == 11 and p["tally"]["dd"] == 1


def test_preseason_does_not_count():
    p = friend()
    uni = {"players": {"p1": p}}
    sim = {"sim_id": "s1", "league_phases": {"prep": "preseason"}}
    postsim.step_traits(uni, sim, {"p1": [line(tpm=70)]}, {}, {})
    assert p["tally"]["tpm"] == 0 and not uni.get("events")
    sim = {"sim_id": "s2", "league_phases": {"prep": "regular"}}
    postsim.step_traits(uni, sim, {"p1": [line(tpm=70)]}, {}, {})
    assert p["tally"]["tpm"] == 70 and p["traits"]["sniper"]["tier"] == 1
    assert uni["events"][0]["type"] == "trait_earned" and uni["events"][0]["payload"]["trait"] == "Sniper"


def test_a_rerun_of_the_same_sim_counts_nothing_twice():
    p = friend()
    uni = {"players": {"p1": p}}
    sim = {"sim_id": "s1", "league_phases": {"prep": "regular"}}
    first = traits.settle(p, [line(tpm=70)], "s1")
    again = traits.settle(p, [line(tpm=70)], "s1")
    assert p["tally"]["tpm"] == 70 and [t["id"] for t in again] == [t["id"] for t in first] == ["sniper"]
    postsim.step_traits(uni, sim, {"p1": [line(tpm=70)]}, {}, {})
    assert p["tally"]["tpm"] == 70 and len(uni["events"]) == 1


def test_units_are_per_level_and_prep_games_are_worth_more():
    for level in ("prep", "college", "pro"):
        assert set(traits.UNITS[level]) == {t["stat"] for t in traits.CATALOG.values()}
    for stat in ("tpm", "pts", "blk", "min"):
        assert traits.UNITS["prep"][stat] < traits.UNITS["pro"][stat]
    games = [line(tpm=3, pts=20, blk=1, reb=6)] * 10
    kid, pro = friend(), friend(level="pro")
    traits.settle(kid, games, "s1")
    traits.settle(pro, games, "s1")
    assert kid["tally"] == pro["tally"], "raw counts are the same"
    for stat in ("tpm", "pts", "blk", "reb", "min"):
        assert kid["trait_prog"][stat] > 2 * pro["trait_prog"][stat], stat
    one = friend(level="college")
    traits.settle(one, [line(tpm=traits.UNITS["college"]["tpm"])], "s1")
    assert abs(one["trait_prog"]["tpm"] - 1.0) < 1e-3, "a good season at his level is one season of progress"


def test_promotion_keeps_progress_and_weighs_new_games_at_the_new_level():
    p = friend()
    traits.settle(p, [line(tpm=68)], "s1")
    assert p["traits"]["sniper"]["tier"] == 1 and abs(p["trait_prog"]["tpm"] - 2.0) < 1e-3
    p["level"] = "pro"
    traits.settle(p, [], "s2")
    assert abs(p["trait_prog"]["tpm"] - 2.0) < 1e-3 and p["traits"]["sniper"]["tier"] == 1
    traits.settle(p, [line(tpm=720)], "s3")
    assert abs(p["trait_prog"]["tpm"] - 6.0) < 1e-3 and p["traits"]["sniper"]["tier"] == 2
    assert p["tally"]["tpm"] == 788


def test_old_tallies_migrate_without_losing_a_tier():
    p = friend(level="college", tally={"tpm": 90, "stl": 25, "blk": 140, "pts": 100, "dd": 4},
               traits={"sniper": {"tier": 2, "sim": "old", "n": 0}, "swatter": {"tier": 1, "sim": "old", "n": 1}})
    fresh = traits.settle(p, [line(tpm=0, stl=0, blk=0, pts=0)], "s9")
    prog = p["trait_prog"]
    row = {r["id"]: r for r in traits.public(p)["list"]}["sniper"]
    assert p["traits"]["sniper"]["tier"] == 2 and row["se"] >= traits.STEPS[1], "Silver kept, bar starts at Silver"
    assert abs(prog["blk"] - 140 / traits.UNITS["college"]["blk"]) < 1e-3 and p["traits"]["swatter"]["tier"] == 2
    assert [t["id"] for t in fresh] == ["swatter", "double"], "only real new tiers are announced"
    assert abs(prog["stl"] - 25 / traits.UNITS["college"]["stl"]) < 1e-3 and "pickpocket" not in p["traits"]
    assert p["tally"]["tpm"] == 90 and p["tally"]["gp"] == 1


def test_missing_keys_never_crash():
    for p in ({}, {"level": "semi-pro"}, {"tally": None, "traits": None, "game_log": None, "trait_prog": None},
              {"tally": {}, "traits": {"sniper": {}}, "level": "pro"}, {"traits": {"nope": {"tier": 3}}}):
        traits.settle(p, [{"min": 10}], "s1", {"pts": 3})
        traits.settle(p, [], "s2", counts=False)
        pub = traits.public(p)
        assert len(pub["list"]) == len(traits.CATALOG) and traits.apply({"tend": {}}, p) is not None
        assert traits.injury_scale(p) <= 1.0
    assert traits.public({})["list"][0]["left"] >= 1


def test_tiers_only_go_up_and_slots_pick_the_best():
    p = friend(tally={"tpm": 210, "stl": 60, "blk": 25, "pts": 100})
    traits.settle(p, [], "s1")
    assert p["traits"]["sniper"]["tier"] == 2 and p["traits"]["pickpocket"]["tier"] == 1 and "bucket" not in p["traits"]
    assert traits.worn(p) == ["sniper", "pickpocket"], "prep wears two: best tier, then first earned"
    assert traits.worn(dict(p, level="college")) == ["sniper", "pickpocket", "swatter"]
    traits.settle(p, [line(blk=47, tpm=0)], "s2")
    assert traits.worn(p) == ["sniper", "swatter"] and [t["id"] for t in p["traits_new"]] == ["swatter"]
    p["level"] = "pro"
    traits.settle(p, [], "s3")
    assert p["traits"]["swatter"]["tier"] == 2, "a tier is never taken back"


def test_worn_traits_change_the_sim_player():
    p = friend(tally={"tpm": 400, "min": 3500}, level="pro")
    traits.settle(p, [], "s1")
    sp = traits.apply({"tend": {"three": 1.0}, "mods": {"acc3": 0.02}}, p)
    assert sp["mods"]["acc3"] == 0.027 and sp["tend"]["three"] == 1.03
    assert traits.injury_scale(p) == 0.9 and extras.injury_scale(["sig.iron-man"], traits.injury_scale(p)) == 0.45
    assert traits.apply({"tend": {}}, {"name": "CPU"}) == {"tend": {}}


def test_stacked_golds_share_a_cap():
    p = friend(level="pro", traits={t: {"tier": 3, "n": i} for i, t in enumerate(("sniper", "money", "bucket", "magnet"))})
    sp = traits.apply({"tend": {"three": 1.0, "shoot": 1.0}, "mods": {"acc3": 0.01}}, p)
    assert sp["mods"]["acc3"] <= round(0.01 + traits.CAPS["mods"]["acc3"], 3) < 0.01 + 0.021 + 0.021
    one = traits.apply({"tend": {"three": 1.0}}, friend(level="pro", traits={"sniper": {"tier": 3}}))
    assert one["mods"]["acc3"] == 0.021, "a single Gold is never cut"


def test_every_trait_reaches_gold_in_a_long_great_career_but_not_in_prep():
    events = {"dd": line(pts=12, reb=10), "stops": line(stl=2, blk=0), "money": line(fgm=4, fga=6)}
    p = friend()
    for n, level in enumerate(["prep"] * 4 + ["college"] * 4 + ["pro"] * 10):
        p["level"] = level
        games = []
        for t in traits.CATALOG.values():
            many = -(-traits.UNITS[level][t["stat"]] * 5 // 4)
            games += [events[t["stat"]]] * many if t["stat"] in events else [{"min": 1, t["stat"]: many}]
        traits.settle(p, games, f"s{n}")
        if n == 3:
            assert all(t["tier"] < 3 for t in p["traits"].values()), "four great prep seasons are not Gold"
            assert all(t["tier"] >= 1 for t in p["traits"].values()) and len(p["traits"]) == len(traits.CATALOG)
    assert all(p["traits"][tid]["tier"] == 3 for tid in traits.CATALOG), "every trait can reach Gold"


def test_public_shows_real_counts_and_what_is_next():
    p = friend(tally={"tpm": 80, "reb": 60})
    traits.settle(p, [], "s1")
    pub = traits.public(p)
    rows = {r["id"]: r for r in pub["list"]}
    assert pub["slots"] == 2 and pub["level"] == "prep" and pub["worn"] == ["sniper"] and pub["new"][0]["name"] == "Sniper"
    s = rows["sniper"]
    assert s["label"] == "Bronze" and s["worn"] and s["count"] == 80 and s["next_label"] == "Silver"
    assert s["from_se"] == traits.STEPS[0] and s["next_se"] == traits.STEPS[1] and s["season"] == traits.UNITS["prep"]["tpm"]
    assert s["left"] == traits.STEPS[1] * traits.UNITS["prep"]["tpm"] - 80 and 0 <= s["pct"] < 100
    g = rows["glass"]
    assert g["tier"] == 0 and g["count"] == 60 and g["left"] == traits.STEPS[0] * traits.UNITS["prep"]["reb"] - 60
    assert g["pct"] == int(60 / traits.UNITS["prep"]["reb"] / traits.STEPS[0] * 100) and g["noun"] == ["rebound", "rebounds"]
    traits.settle(p, [line(tpm=9999)], "s2")
    s = {r["id"]: r for r in traits.public(p)["list"]}["sniper"]
    assert s["next_se"] is None and s["left"] is None and s["pct"] == 100 and s["label"] == "Gold"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("traits tests ok")
