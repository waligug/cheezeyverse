"""Review 3, findings 7 (legacy tally conversion) and 15 (a new shooting Gold must not shrink older ones)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import traits  # noqa: E402


def line(**kw):
    base = {"min": 20, "pts": 8, "reb": 4, "ast": 2, "stl": 1, "blk": 0, "tov": 1, "pf": 1, "fgm": 3, "fga": 7,
            "tpm": 1, "tpa": 3, "ftm": 1, "fta": 2, "oreb": 1, "gs": 0}
    return dict(base, **kw)


def friend(**kw):
    return dict({"id": "p1", "name": "Tom Goldman", "friend": True, "status": "active", "level": "prep", "game_log": []}, **kw)


MOVED = [{"event": "moved", "season": 2025, "from": "prep", "to": "college"}]


def test_a_combined_old_tally_is_not_counted_twice():
    p = friend(tally={"gp": 11, "pts": 117, "dd": 1})
    totals = {"gp": 10, "pts": 100, "dd": 0, "ev_gp": 10, "post": {"gp": 1, "pts": 17, "dd": 1}}
    for _ in range(3):
        traits.settle(p, [], "first", totals, seq=12)
        assert (p["tally"]["gp"], p["tally"]["pts"], p["tally"]["dd"]) == (11, 117, 1), p["tally"]
    book = p["trait_book"]
    assert book["lv"]["prep"]["reg"] == {"gp": 10, "pts": 100} and book["lv"]["prep"]["post"] == {"gp": 1, "pts": 17, "dd": 1}
    assert not book.get("rest", {}).get("n") and not book.get("est"), "everything was placed, so it is exact"


def test_playoff_lines_in_the_same_sim_are_not_counted_twice():
    p = friend(tally={"gp": 10, "pts": 100})
    traits.settle(p, [line(pts=17)], "s1", {"gp": 10, "pts": 100, "post": {"gp": 1, "pts": 17}}, playoffs=True, seq=1)
    assert (p["tally"]["gp"], p["tally"]["pts"]) == (11, 117), p["tally"]


def test_an_explicit_zero_from_the_world_is_respected():
    p = friend(level="college", tally={"tpm": 68, "gp": 20}, history=MOVED)
    traits.settle(p, [], "s1", {"gp": 5, "tpm": 0}, seq=1)
    assert p["trait_book"]["lv"]["college"]["reg"].get("tpm", 0) == 0
    assert p["trait_book"]["rest"]["n"] == {"gp": 15, "tpm": 68}
    assert abs(float(traits.progress(p)["tpm"]) - 2.0) < 1e-9 and p["traits"]["sniper"]["tier"] == 1


def test_unknown_history_has_its_own_bucket_that_never_grows():
    p = friend(level="pro", tally={"tpm": 300, "gp": 120}, history=MOVED + [{"event": "moved", "from": "college", "to": "pro"}])
    traits.settle(p, [line(tpm=3)], "s1", {"gp": 30, "tpm": 90}, seq=1)
    rest = json.loads(json.dumps(p["trait_book"]["rest"]))
    assert rest["n"]["tpm"] == 300 - 87 and set(rest["levels"]) >= {"prep", "college"}
    for n in range(2, 6):
        traits.settle(p, [line(tpm=3)], f"s{n}", {"gp": 29 + n, "tpm": 87 + 3 * n}, seq=n)
    assert p["trait_book"]["rest"] == rest, "the old bucket is never added to"
    assert p["tally"]["tpm"] == 213 + 102
    assert p["trait_book"]["est"], "an unplaced history is on record as an estimate"


def test_earlier_levels_do_not_collapse_into_the_last_one():
    p = friend(level="pro", tally={"blk": 30}, history=MOVED + [{"event": "moved", "from": "college", "to": "pro"}])
    traits.settle(p, [], "s1", {"gp": 3, "blk": 0}, seq=1)
    assert abs(float(traits.progress(p)["blk"]) - 30 / traits.UNITS["prep"]["blk"]) < 1e-9, "priced at the kindest level"


def test_a_late_first_look_from_the_world_takes_his_own_games_out_of_the_old_bucket():
    p = friend(level="college", tally={"tpm": 80, "gp": 25}, history=MOVED)
    traits.settle(p, [], "pre", None, counts=False)
    assert p["trait_book"]["rest"]["n"]["tpm"] == 80
    full = dict({k: 0 for k in traits.KEYS}, gp=6, tpm=12, ev_gp=6, post={})
    traits.settle(p, [line(tpm=2)], "s1", full, seq=1)
    assert p["trait_book"]["rest"]["n"]["tpm"] == 70, "his 10 earlier college threes were in the old tally"
    assert p["tally"]["tpm"] == 82 and p["trait_book"]["rest"]["levels"] == ["prep"]
    traits.settle(p, [line(tpm=2)], "s2", {"gp": 7, "tpm": 14}, seq=2)
    assert p["tally"]["tpm"] == 84 and p["trait_book"]["rest"]["n"]["tpm"] == 70


def test_the_conversion_runs_once():
    p = friend(level="college", tally={"tpm": 68, "pts": 500, "dd": 2}, history=MOVED)
    traits.settle(p, [], "s1", {"gp": 5, "tpm": 3, "pts": 40}, seq=1)
    first = json.loads(json.dumps(p["trait_book"]))
    p["tally"] = {"tpm": 999}
    traits.settle(p, [], "s1", {"gp": 5, "tpm": 3, "pts": 40}, seq=1)
    traits.settle(p, [], "s1b", {"gp": 5, "tpm": 3, "pts": 40}, counts=False)
    assert p["trait_book"]["rest"] == first["rest"] and p["trait_book"]["lv"] == first["lv"]
    assert p["tally"]["tpm"] == 68


def test_a_held_tier_survives_a_smaller_rebuild():
    p = friend(level="college", tally={"tpm": 5}, traits={"sniper": {"tier": 2, "n": 0}}, history=MOVED)
    traits.settle(p, [], "s1", {"gp": 2, "tpm": 1}, seq=1)
    assert p["traits"]["sniper"]["tier"] == 2


def test_undated_log_games_never_make_events():
    p = friend(game_log=[dict(min=12, pts=10, reb=10)] * 4)
    traits.settle(p, [], "sim", {"gp": 4, "pts": 10}, counts=False)
    assert p["tally"]["dd"] == 0
    q = friend(game_log=[dict(line(pts=12, reb=11), phase="regular")] * 3)
    traits.settle(q, [], "s1", {"gp": 3, "pts": 36}, seq=1)
    assert q["tally"]["dd"] == 0 and q["trait_book"]["est"]["events"] == {"games_unseen": {"prep": 3}}


def gold(*ids, **kw):
    return friend(level="pro", traits={t: {"tier": 3, "n": i} for i, t in enumerate(ids)}, **kw)


def mods(p):
    return traits.apply({"tend": {}, "mods": {}}, p)["mods"]


def test_a_new_shooting_gold_never_shrinks_the_ones_he_had():
    two, three = mods(gold("sniper", "money")), mods(gold("sniper", "money", "putback"))
    for k in ("acc3", "accMid", "accRim"):
        assert three.get(k, 0) >= two.get(k, 0), (k, two, three)
    one = mods(gold("sniper"))
    assert two["acc3"] >= one["acc3"] and two.get("accMid", 0) > 0
    assert three["reb"] > 0, "a capped trait still gives what is not shooting"


def test_the_shooting_cap_still_holds_and_goes_in_earned_order():
    p = gold("sniper", "money", "putback", "magnet")
    share = traits.shooting_room(p, traits.worn(p))
    assert share["sniper"] == 1.0 and abs(share["money"] - 0.25) < 1e-9 and share["putback"] == 0 and share["magnet"] == 0
    used = sum(share[t] * traits._held(p, t) / 3 for t in share)
    assert abs(used - traits.STACK) < 1e-9
    late = gold("money", "sniper")
    assert traits.shooting_room(late, traits.worn(late))["money"] == 1.0, "whoever came first keeps his room"


def test_earned_order_is_stable_for_old_traits_and_upgrades():
    p = friend(level="pro", traits={"money": {"tier": 3, "sim": "old"}, "putback": {"tier": 1, "sim": "old"}})
    first = traits.shooting_room(p, traits.worn(p))
    traits.settle(p, [dict(min=30, tpm=traits.UNITS["pro"]["tpm"] * 22)], "s1")
    traits.settle(p, [dict(min=30, oreb=traits.UNITS["pro"]["oreb"] * 22)], "s2")
    assert [p["traits"][t]["n"] for t in ("putback", "money", "sniper")] == [0, 1, 2], "old ones numbered first, as worn"
    room = traits.shooting_room(p, traits.worn(p))
    assert list(first) == ["putback", "money"] and list(room) == ["putback", "money", "sniper"], (first, room)
    assert room["putback"] == 1.0 and room["sniper"] == 0, "the newest Gold gets only what is left"
    used = sum(room[t] * traits._held(p, t) / 3 for t in room)
    assert abs(used - traits.STACK) < 1e-9, "an upgrade of an older trait moves room, it never loses any"
    q = friend(traits={"sniper": {"tier": 1, "n": 0}, "glass": {"tier": 2, "n": 4}})
    traits.settle(q, [dict(min=30, ast=traits.UNITS["prep"]["ast"] * 2)], "s1")
    assert q["traits"]["general"]["n"] == 5, "a new trait comes after every one he has"


def test_an_unnumbered_trait_never_lowers_an_earlier_one():
    p = friend(level="pro", traits={"sniper": {"tier": 3}, "money": {"tier": 3}})
    traits.settle(p, [], "s1")
    assert [p["traits"][t]["n"] for t in ("sniper", "money")] == [0, 1], "numbered once, in the order they were worn"
    two = mods(p)
    p["traits"]["putback"] = {"tier": 3}
    three = mods(p)
    for k in ("acc3", "accMid", "accRim"):
        assert three.get(k, 0) >= two.get(k, 0), (k, two, three)
    traits.settle(p, [], "s2")
    assert p["traits"]["putback"]["n"] == 2 and mods(p) == three, "numbering it later changes nothing"
    q = friend(level="pro", traits={"money": {"tier": 3, "n": 7}, "sniper": {"tier": 3}})
    assert traits.shooting_room(q, traits.worn(q)) == {"money": 1.0, "sniper": 0.25}, "a numbered trait goes first"
    traits.settle(q, [], "s1")
    assert q["traits"]["sniper"]["n"] == 8


def test_the_site_is_told_which_traits_are_capped():
    p = gold("sniper", "money", "putback")
    traits.settle(p, [], "s1")
    rows = {r["id"]: r for r in traits.public(p)["list"]}
    assert not rows["sniper"]["capped"] and rows["money"]["capped"] and rows["putback"]["capped"]
    assert not rows["glass"]["capped"]
    solo = gold("sniper")
    traits.settle(solo, [], "s1")
    assert not any(r["capped"] for r in traits.public(solo)["list"])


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
