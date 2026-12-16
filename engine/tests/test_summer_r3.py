"""Your Summer, third review: a finished summer cannot change after the reveal (finding 8) and no result line
contradicts what it pays (finding 13)."""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "content"))
sys.dont_write_bytecode = True  # nothing new under content/, it ships

from cv.season import progression as prog  # noqa: E402
from cv.season import summer  # noqa: E402
from test_summer import FILL, PREP, PRO, fixture_content, run  # noqa: E402

import summer_check  # noqa: E402

TRAINING = {"focuses": {"shooting": {"ratings": ["3pShot", "JumpShot", "FtShot"]}}}
REAL = json.loads((Path(__file__).resolve().parents[2] / "content" / "summer.json").read_text(encoding="utf-8"))
FULL = run(("fun", 0), ("p_job", 0), ("a", 0), ("p_family", 1), ("a", 0), ("p_travel", 0), ("a", 0), ("p_nothing", 0), ("a", 0), ("gym", 0))


def started(r, **kw):
    """A run as the database stores it at the first pick, with this build's identity unless a test says otherwise."""
    build = {"rules": summer.RULES, "math": None, "replay": summer.REPLAY, "focus_ratings": None}
    return dict(r, level="prep", focus="shooting", ratings={}, sim_id=12, **{**build, **kw})


def bumped(c):
    """The same game one version later, with a richer job."""
    v = copy.deepcopy(c)
    v["version"] += 1
    next(a for a in v["activities"] if a["id"] == "p_job")["grades"]["great"]["effects"]["points"] += 5
    return v


def test_content_version_is_pinned_at_the_first_pick():
    """Finding 8a: a content edit between the reveal and the offseason sim must not reprice a run."""
    c = fixture_content()
    r = started(FULL, version=c["version"], replay=summer.replay_fingerprint(c))  # what the database stored under that release
    seen = summer.resolve(c, PREP, r, 2026, "s", TRAINING, FILL)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / f"summer-v{c['version']}.json").write_text(json.dumps(c), encoding="utf-8")
        old, summer.ARCHIVE = summer.ARCHIVE, Path(tmp)
        try:
            later = summer.resolve(bumped(c), PREP, r, 2026, "s", TRAINING, FILL)
            fresh = summer.resolve(bumped(c), PREP, dict(r, version=c["version"] + 1, replay=summer.REPLAY), 2026, "s", TRAINING, FILL)
            lost = summer.resolve(bumped(c), PREP, dict(r, version=99), 2026, "s", TRAINING, FILL)
        finally:
            summer.ARCHIVE = old
    assert later["totals"] == seen["totals"] and later["weeks"] == seen["weeks"], (later["totals"], seen["totals"])
    assert later["version"] == c["version"] and not later["content_changed"]
    assert fresh["totals"]["points"] == seen["totals"]["points"] + 5 and not fresh["content_changed"]
    assert lost["content_changed"] and lost["version"] == c["version"] + 1, "an unknown version is priced now and says so"


def test_a_replaced_offseason_sim_carries_the_run_over_out_loud():
    """Finding 8b: the run keeps its picks and prices, and the journal says it moved to a new sim."""
    c = fixture_content()
    cfg = prog.ProgressionConfig(seed="s", training=TRAINING, summer=c)

    def settle(sim_id):
        p = dict(PREP, id="p1", friend=True, status="active", fans=0, morale=50, ratings={"3pShot": 50}, summer_run=started(FULL, version=c["version"]))
        uni = {"calendar": {"season": 2026}, "players": {"p1": p}, "ledger": {}, "db": {"current": {"key": "o", "id": sim_id}}}
        summer.step_summer(uni, cfg)
        return p["summer"]
    same, moved = settle(12), settle(13)
    assert "carried_from" not in same and moved["carried_from"] == 12
    assert moved["totals"] == same["totals"] and moved["weeks"] == same["weeks"]
    r = dict(started(FULL, version=c["version"]), sim_id=13, carried_from=12)
    assert summer.resolve(c, PREP, r, 2026, "s", TRAINING, None, 13)["carried_from"] == 12, "moved by the database at a later pick"


def test_the_age_he_played_with_is_checked_at_settlement():
    """Finding 8c: the run keeps the age the page used. If the engine's age prices differently, the journal says so."""
    c = fixture_content()
    r = dict(run(("grinders", 1)), level="pro", focus="shooting", ratings={}, sim_id=12, version=2)
    same = summer.resolve(c, dict(PRO, age=30), dict(r, age=30), 2026, "s", TRAINING)
    older = summer.resolve(c, dict(PRO, age=30), dict(r, age=29), 2026, "s", TRAINING)
    assert "age_changed" not in same and same["band"] == "vet"
    assert older["age_changed"] == {"saw": 29, "used": 30}
    assert "age_changed" not in summer.resolve(c, dict(PRO, age=30), r, 2026, "s", TRAINING), "no stored age, nothing to compare"


def test_a_tired_bust_keeps_only_what_hurts_from_the_twist():
    """Finding 13: 'No tour, no check' paid two points and ten fans."""
    xs = ["grinders", "x_body", "a", "x_body", "b", "x_body", "a", "x_tour", "a"]
    picks = [{"c": x, "r": 0} for x in xs]
    picks[-1]["r"] = 19999
    w = summer.play(REAL, "pro", picks)["weeks"][-1]
    assert w["tired"] and w["grade"] == "bust" and w["twist"]["label"] == "Add the second opening"
    assert w["effects"] == {"morale": -1}, w["effects"]
    assert w["twist"]["effects"] == {}, "the twist row shows what it really paid"


def test_a_crew_bonus_needs_him_to_show_up_every_week():
    """Finding 13: picking the fun crew and then disappearing paid 15 fans."""
    c = fixture_content()
    gone = summer.resolve(c, PREP, run(("fun", 0)), 2026, "s", TRAINING)
    assert gone["totals"].get("fans", 0) == 0 and "crew" not in [e["id"] for e in gone["end"]]
    stayed = summer.resolve(c, PREP, run(*[(x, 0) for x in ("fun", "p_job", "a", "p_family", "a", "p_travel", "a", "p_nothing", "a")]),
                            2026, "s", TRAINING)
    assert next(e for e in stayed["end"] if e["id"] == "crew")["effects"] == {"fans": 15}, "every week played, the finale is not a week"
    jerks = summer.resolve(c, PREP, run(("jerkoffs", 0)), 2026, "s", TRAINING)
    assert next(e for e in jerks["end"] if e["id"] == "crew")["effects"] == {"trust": -2}, "what hurts still lands"


def checker(fn, *args):
    summer_check.problems.clear()
    fn(*args)
    out = list(summer_check.problems)
    summer_check.problems.clear()
    return out


def test_checker_catches_a_no_pay_line_that_pays():
    c = fixture_content()
    act = next(a for a in c["activities"] if a["id"] == "p_job")
    act["grades"]["bust"]["lines"][0] = "The boss sent you home early and the week paid nothing at all."
    found = checker(summer_check.check_pay_claims, c)
    assert any("p_job.bust[0]" in p for p in found), found
    act["grades"]["bust"]["lines"][0] = "The boss sent you home early. You kept the tips you made."
    assert not checker(summer_check.check_pay_claims, c)


def test_checker_catches_an_option_beaten_at_full_energy():
    bed = {"id": "bed", "label": "Sleep in", "energy": 1, "effects": {"morale": 1}}
    grill = {"id": "grill", "label": "Work the grill", "effects": {"fans": 20, "morale": 1}}
    assert any("full energy" in p for p in checker(summer_check.check_choice, "x", [grill, bed]))
    assert not checker(summer_check.check_choice, "x", [grill, dict(bed, effects={"morale": 2})])


def test_real_content_passes_the_stronger_checker():
    summer_check.problems.clear()
    summer_check.check_rules(copy.deepcopy(REAL))
    summer_check.check_all_lines(copy.deepcopy(REAL))
    summer_check.check_pay_claims(copy.deepcopy(REAL))
    found = list(summer_check.problems)
    summer_check.problems.clear()
    assert not found, found[:10]


def test_numbers_cannot_change_without_a_new_version():
    """The pin only works if the numbers behind a version never move. The checker holds a fingerprint of them."""
    assert REAL.get("math") == summer_check.fingerprint(REAL)
    v = copy.deepcopy(REAL)
    v["activities"][0]["grades"]["great"]["effects"]["points"] = v["activities"][0]["grades"]["great"]["effects"].get("points", 0) + 1
    assert summer_check.fingerprint(v) != REAL["math"]
    t = copy.deepcopy(REAL)
    t["activities"][0]["grades"]["great"]["lines"][0] = "A different line of words for the same week."
    assert summer_check.fingerprint(t) == REAL["math"], "rewording a line is not a new game"


def test_no_scene_or_result_twice_until_the_pool_is_used_up():
    """Fourth review: the same breakfast scene and the same pretzel line in weeks two and four."""
    c = fixture_content()
    st = summer.replay(c, PREP, run(("family", 0), ("p_camp", 0), ("b", 0), ("p_camp", 3), ("b", 0), ("p_job", 0), ("b", 0), ("p_camp", 6),
                                    ("b", 0)), 2026)
    camp = [w for w in st["weeks"] if w["activity"] == "p_camp"]
    assert [w["twist"]["index"] for w in camp] == [0, 1, 2], "every camp scene once before any comes back"
    seen = {}
    for w in camp:
        seen.setdefault(w["grade"], []).append(w["line_index"])
    assert all(len(set(v)) == len(v) for v in seen.values()), "no result line twice for one grade"
    used = [0, 1, 2]
    assert summer.fresh(3, 0, used) == 0 and used == [2, 0], "a used up pool starts over, never with the one just seen"
    assert summer.fresh(1, 5, []) == 0


def test_a_run_is_settled_by_its_own_revision_or_says_so():
    """Code review 4, finding 7: the same picks under the same version paid 8, then 11, after the rotation changed."""
    c = fixture_content()
    good = started(FULL, version=c["version"], rules=summer.RULES)
    j = summer.resolve(c, PREP, good, 2026, "seed", TRAINING, FILL)
    assert "rules_changed" not in j and not j["content_changed"]
    old = summer.resolve(c, PREP, dict(good, rules=1), 2026, "seed", TRAINING, FILL)
    assert old["rules_changed"] == {"saw": 1, "used": summer.RULES}, "older rules are gone: settled by these, out loud"
    assert summer.resolve(c, PREP, {k: v for k, v in good.items() if k != "rules"}, 2026, "seed", TRAINING, FILL)["rules_changed"]["saw"] is None
    assert summer.resolve(c, PREP, {k: v for k, v in good.items() if k != "version"}, 2026, "seed", TRAINING, FILL)["content_changed"], \
        "a started run with no version is flagged, not silently priced"
    assert summer.resolve(c, PREP, dict(good, version=999), 2026, "seed", TRAINING, FILL)["content_changed"]
    assert "rules_changed" not in summer.resolve(c, PREP, None, 2026, "seed", TRAINING, FILL), "a no-show started nothing"


def test_two_releases_with_one_version_are_told_apart():
    """Review 5, finding 8: content edited under the same version and rules paid 11 points, then 8, with no flag. The
    run stores the build it was priced with: content fingerprint and replay fingerprint."""
    c = dict(fixture_content(), math="aaaa")
    good = started(FULL, version=c["version"], math="aaaa")
    assert not summer.resolve(c, PREP, good, 2026, "s", TRAINING, FILL)["content_changed"]
    assert summer.resolve(dict(c, math="bbbb"), PREP, good, 2026, "s", TRAINING, FILL)["content_changed"], "other numbers, same version"
    assert summer.resolve(c, PREP, dict(good, replay="0000"), 2026, "s", TRAINING, FILL)["content_changed"], "other replay code"
    for gone in ("math", "replay", "rules", "focus_ratings"):
        lacks = {k: v for k, v in good.items() if k != gone}
        assert summer.resolve(c, PREP, lacks, 2026, "s", TRAINING, FILL)["content_changed"], f"a started run without {gone}"
    assert not summer.resolve(c, PREP, None, 2026, "s", TRAINING, FILL)["content_changed"], "a no-show started nothing"
    assert summer.build_key(REAL) == f"{REAL['version']}.{summer.RULES}.{REAL['math']}.{summer.REPLAY}"


def test_an_archive_that_no_longer_replays_stops_the_offseason():
    """Review 6, finding 5: a version 2 archive paid 8 instead of 11 under version 3 with other rotation code, and said
    nothing. Settlement now replays the archive with the installed code and compares the run's stored fingerprint."""
    c = fixture_content()
    r = started(FULL, version=c["version"], replay=summer.replay_fingerprint(c))
    cfg = prog.ProgressionConfig(seed="s", training=TRAINING, summer=bumped(c))

    def settle(run_):
        p = dict(PREP, id="p1", name="Sam", friend=True, status="active", fans=0, morale=50, ratings={"3pShot": 50}, summer_run=run_)
        uni = {"calendar": {"season": 2026}, "players": {"p1": p}, "ledger": {}, "db": {"current": {"key": "o", "id": 12}}}
        summer.step_summer(uni, cfg)
        return p["summer"]
    keep = summer.fresh

    def back_to_back_only(n, r_, used):  # other rotation code, as in the review
        used.append(r_ % n)
        return r_ % n
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / f"summer-v{c['version']}.json").write_text(json.dumps(c), encoding="utf-8")
        old, summer.ARCHIVE = summer.ARCHIVE, Path(tmp)
        try:
            assert summer.unreplayable(bumped(c), r, 2026) is None
            assert not settle(r)["content_changed"], "the archive replays as it did: paid what he was shown"
            summer.fresh, summer._PRINTS = back_to_back_only, {}
            why = summer.unreplayable(bumped(c), r, 2026)
            assert why and "no longer replays" in why, why
            assert summer.resolve(bumped(c), PREP, r, 2026, "s", TRAINING, FILL)["content_changed"]
            try:
                settle(r)
                raise AssertionError("an archive that pays differently must stop the offseason")
            except summer.SummerRefused as e:
                assert "p1 (Sam)" in str(e) and summer.REPRICE in str(e), e
            os.environ[summer.REPRICE] = "1"
            assert settle(r)["content_changed"], "Gug chose to settle by today's rules: the journal says so"
        finally:
            os.environ.pop(summer.REPRICE, None)
            summer.fresh, summer._PRINTS, summer.ARCHIVE = keep, {}, old
    assert "missing" in summer.unreplayable(bumped(c), r, 2026), "no archive at all"
    nocontent = prog.ProgressionConfig(seed="s", training=TRAINING, summer=None)
    p = dict(PREP, id="p1", friend=True, status="active", summer_run=r)
    try:
        summer.step_summer({"calendar": {"season": 2026}, "players": {"p1": p}}, nocontent)
        raise AssertionError("missing content with a played summer must stop the offseason")
    except summer.SummerRefused as e:
        assert "summer.json is missing" in str(e)
    assert summer.step_summer({"calendar": {"season": 2026}, "players": {"p1": dict(p, summer_run=None)}}, nocontent) == {"skipped": True}


def test_the_ratings_mapped_at_the_first_pick_are_paid():
    """A training.json change during the window cannot move what his focus pays."""
    moved = {"focuses": {"shooting": {"ratings": ["Passing", "Handling"]}}}
    run = started(FULL, version=2, rules=summer.RULES, focus_ratings=["3pShot", "JumpShot", "FtShot"])
    assert summer.focus_ratings(PREP, moved, run, 2026) == ("3pShot", "JumpShot", "FtShot")
    assert summer.focus_ratings(PREP, moved, started(FULL), 2026) == ("Passing", "Handling"), "older runs map as before"
    assert summer.focus_ratings(PREP, moved, dict(run, focus_ratings=["Nope"]), 2026) == ("Passing", "Handling"), "junk is ignored"


def test_checker_catches_new_rules_or_training_under_the_same_revision():
    root = Path(__file__).resolve().parents[2]
    assert not checker(summer_check.check_build, REAL), "the build, both replays and the training map agree"
    keep = summer.fresh

    def back_to_back_only(n, r, used):  # the rotation before this revision
        i = r % n if n > 1 else 0
        if n > 1 and used and used[-1] == i:
            i = (i + 1) % n
        used.append(i)
        return i
    summer.fresh = back_to_back_only
    try:
        assert any(p.startswith("replay:") for p in checker(summer_check.check_build, REAL))
    finally:
        summer.fresh = keep
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for rel in ("web/js/me/summer.js", "db/functions.sql", "db/migrations/2026-12-17-summer.sql", "game/training.json"):
            (t / rel).parent.mkdir(parents=True, exist_ok=True)
            (t / rel).write_text((root / rel).read_text(encoding="utf-8"), encoding="utf-8")
        tr = json.loads((t / "game/training.json").read_text(encoding="utf-8"))
        tr["focuses"][0]["ratings"] = ["Passing", "Handling"]
        (t / "game/training.json").write_text(json.dumps(tr), encoding="utf-8")
        found = checker(summer_check.check_build, REAL, t)
        assert any("cv2_summer_build" in p for p in found), found  # runs freeze the mapped ratings; the database must map like training.json
        js = (t / "web/js/me/summer.js").read_text(encoding="utf-8").replace("export const RULES = ", "export const RULES = 9 + ")
        (t / "web/js/me/summer.js").write_text(js, encoding="utf-8")
        assert any(p.startswith("rules:") for p in checker(summer_check.check_build, REAL, t))


def test_no_twist_option_is_a_free_win_on_average():
    """Code review 4, finding 10: better odds are only worth what they pay, with the tank clamped."""
    found = checker(summer_check.check_expected, copy.deepcopy(REAL))
    assert not found, found[:5]
    c = copy.deepcopy(REAL)
    nap = next(o for t in next(a for a in c["activities"] if a["id"] == "p_travel")["twists"] for o in t["options"] if o["label"] == "Nap under the bleachers")
    nap.pop("effects", None)
    assert any("Nap under the bleachers" in p for p in checker(summer_check.check_expected, c)), "a nap that only pays energy loses on empty"


if __name__ == "__main__":
    bad = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                bad += 1
                print("FAIL", name, type(e).__name__, str(e)[:200])
    print("summer r3 tests", "ok" if not bad else f"{bad} failed")
    sys.exit(1 if bad else 0)
