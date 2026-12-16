import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import progression as prog, summer  # noqa: E402

TRAINING = {"focuses": {"shooting": {"ratings": ["3pShot", "JumpShot", "FtShot"]}}}
SHOOT = ("3pShot", "JumpShot", "FtShot")
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "summer_parity.json"
FILL = {"name": "Gravy Jones", "city": "Wheel City", "coach": "Coach Hale"}


def lines(tag, n=3):
    return [f"{tag} line {i} for {{name}} with {{crew}}." for i in range(n)]


def twist(tag, a, b):
    return {"text": f"{tag} scene in {{city}}.", "options": [dict(label=f"{tag} A", **a), dict(label=f"{tag} B", **b)]}


def activity(aid, kind, energy, odds, grades, bands=("prep",)):
    a = {"id": aid, "kind": kind, "energy": energy, "bands": list(bands), "name": aid.title() + " in {city}", "odds": odds,
         "grades": {g: {"effects": e, "lines": lines(f"{aid} {g}")} for g, e in zip(summer.GRADES, grades)},
         "twists": [twist(f"{aid} t0", {"energy": -1, "edge": 0.15}, {"energy": 1, "edge": -0.1}),
                    twist(f"{aid} t1", {"energy": -1, "edge": 0.1, "effects": {"trust": 1}}, {"effects": {"morale": 1, "fans": 10}}),
                    twist(f"{aid} t2", {"edge": 0.1, "effects": {"morale": -2}}, {"effects": {"points": 2}})]}
    if kind == "work":
        a["tired_lines"] = lines(f"{aid} tired", 2)
    return a


def fixture_content():
    """Small content shaped like content/summer.json: prep has finales, pro has none (a 9 step summer)."""
    W, L = [0.3, 0.5, 0.2], [0.35, 0.55, 0.1]
    acts = [
        activity("p_travel", "work", -2, W, [{"focus": 2, "fans": 30, "trust": 1}, {"focus": 1, "fans": 10}, {"morale": -2}]),
        activity("p_camp", "work", -1, W, [{"focus": 1, "ratings": {"Passing": 1}}, {"focus": 1}, {"morale": -1}]),
        activity("p_job", "life", -1, L, [{"points": 12, "fans": 10}, {"points": 8}, {"points": 4, "morale": -2}]),
        activity("p_family", "people", 1, L, [{"morale": 5, "points": 4}, {"morale": 3, "points": 2}, {"morale": 1}]),
        activity("p_nothing", "nothing", 2, W, [{"morale": 4}, {"morale": 2}, {"morale": -1, "trust": -1}]),
        activity("x_body", "work", -1, W, [{"ratings": {"Stamina": 1, "Strength": 1}}, {"ratings": {"Stamina": 1}}, {"morale": -1}], ("pro", "vet")),
        activity("x_family", "people", 1, L, [{"morale": 5}, {"morale": 3}, {"morale": 1}], ("pro", "vet")),
        activity("x_nothing", "nothing", 2, W, [{"morale": 4}, {"morale": 2}, {"morale": -1}], ("pro", "vet")),
    ]
    crew = lambda cid, great, bust, effects: {"id": cid, "names": {"prep": cid.title(), "pro": cid.upper(), "vet": cid.upper()},
                                              "blurbs": {"prep": "b", "pro": "b", "vet": "b"}, "great": great, "bust": bust, "effects": effects,
                                              "lines": {"prep": lines(f"{cid} end"), "pro": lines(f"{cid} end"), "vet": lines(f"{cid} end")}}
    fin = lambda tag: {"text": f"{tag} finale with {{coach}}.", "options": [
        {"id": "gym", "label": "Open gym", "energy": -1, "effects": {"focus": 1, "trust": 1}, "lines": lines(f"{tag} gym")},
        {"id": "dinner", "label": "Family dinner", "energy": 1, "effects": {"morale": 2}, "lines": lines(f"{tag} dinner")},
        {"id": "swing", "label": "Rope swing", "effects": {"fans": 20, "morale": 1}, "lines": lines(f"{tag} swing")}]}
    pro = ["x_body", "x_family", "x_body", "x_nothing"]
    return {"version": 2, "weeks": 4, "energy": {"start": 3, "max": 5}, "kinds": {"work": "Work", "people": "People", "life": "Life", "nothing": "Rest"},
            "growth": {"budget": 50000, "age": [[27, 10000], [30, 8500], [33, 7000], [99, 5500]],
                       "rating": [[60, 10000], [70, 8500], [80, 7000], [90, 5500], [100, 4000], [999, 2500]]},
            "default": {"crew": "family", "weeks": {"prep": ["p_camp", "p_family", "p_job", "p_nothing"], "pro": pro, "vet": pro}},
            "endings": {"variety": {"kinds": 3, "need": "work", "effects": {"points": 6}, "lines": lines("variety", 4)},
                        "fresh": {"energy": 4, "effects": {"morale": 3}, "lines": lines("fresh", 4)},
                        "cooked": {"energy": 0, "effects": {"morale": -3}, "lines": lines("cooked", 4)},
                        "unplanned": {"lines": lines("unplanned", 4)}, "partial": {"lines": lines("partial", 3)}},
            "crews": [crew("grinders", {"work": 0.15}, {"nothing": 0.15}, {}), crew("family", {"people": 0.2}, {}, {"morale": 2}),
                      crew("fun", {"people": 0.15, "life": 0.15}, {"work": 0.1}, {"fans": 15}),
                      crew("jerkoffs", {"nothing": 0.3}, {"work": 0.2}, {"morale": 3, "trust": -2})],
            "activities": acts, "finales": {"prep": [fin("prep f0"), fin("prep f1")]}}


def run(*picks, season=2026):
    return {"season": season, "picks": [{"c": c, "r": r} for c, r in picks]}


PREP = {"id": "p1", "name": "Gravy Jones", "level": "prep", "age": 15}
PRO = {"id": "p2", "name": "Tom Goldman", "level": "pro", "age": 25}
VET = {"id": "p3", "name": "Old Hoss", "level": "college", "age": 33, "ratings": {"Stamina": 88, "Strength": 79, "3pShot": 59, "JumpShot": 99}}
LIFT = [("grinders", 11), ("x_body", 0), ("a", 0), ("x_family", 2), ("a", 0), ("x_body", 1), ("a", 0), ("x_nothing", 4), ("b", 0)]
CASES = [
    ("full grinders", PREP, run(("grinders", 483920), ("p_camp", 17), ("a", 999001), ("p_camp", 5), ("b", 120000), ("p_family", 7),
                                ("a", 345678), ("p_job", 9), ("b", 765432), ("gym", 2345))),
    ("tired weeks", PREP, run(("grinders", 1), ("p_travel", 0), ("a", 450000), ("p_travel", 3), ("a", 9999), ("p_travel", 6), ("a", 10),
                              ("p_camp", 1), ("b", 9999), ("dinner", 777777))),
    ("repeat and fresh", PREP, run(("family", 2), ("p_nothing", 2), ("b", 104999), ("p_nothing", 2), ("b", 55555), ("p_family", 0),
                                   ("a", 9000), ("p_family", 1), ("b", 3001), ("swing", 123456))),
    ("fun crew", PREP, run(("fun", 9), ("p_job", 1), ("a", 3400), ("p_travel", 2), ("b", 3500), ("p_family", 3), ("a", 8000),
                           ("p_nothing", 4), ("b", 6000), ("dinner", 41))),
    ("jerkoffs", PREP, run(("jerkoffs", 9), ("p_nothing", 0), ("a", 2999), ("p_nothing", 1), ("b", 3000), ("p_camp", 2), ("b", 100),
                           ("p_nothing", 3), ("a", 9999), ("gym", 999999))),
    ("invalid choices", PREP, run(("nope", 5), ("x_body", 4), ("c", 5000), ("p_camp", 8), ("", 7000), ("p_job", 1), ("b", 1),
                                  ("p_job", 2), ("a", 2), ("zzz", 99))),
    ("negative edge", PREP, run(("grinders", 3), ("p_camp", 0), ("b", 4400), ("p_camp", 0), ("b", 1999), ("p_nothing", 0), ("b", 2500),
                                ("p_travel", 0), ("b", 4499), ("gym", 0))),
    ("partial at twist", PREP, run(("fun", 1), ("p_travel", 2), ("a", 3), ("p_job", 4))),
    ("partial at activity", PREP, run(("family", 1))),
    ("at finale", PREP, run(("family", 1), ("p_family", 1), ("a", 1), ("p_job", 1), ("a", 1), ("p_camp", 1), ("a", 1), ("p_job", 1), ("b", 5))),
    ("no run", PREP, None),
    ("old season", PREP, run(("fun", 1), ("p_job", 1), season=2025)),
    ("pro no finale", PRO, run(("grinders", 11), ("x_body", 1), ("a", 7000), ("x_body", 2), ("a", 2000), ("x_family", 3), ("b", 9000),
                               ("x_nothing", 4), ("b", 4321))),
    ("vet frozen", VET, dict(run(*LIFT), level="pro", focus="shooting", version=2, ratings={"Stamina": 124, "Strength": 50})),
    ("vet unfrozen ratings", dict(VET, level="pro"), run(*LIFT)),
    ("young lift", dict(PRO, ratings={"Stamina": 45}), run(*LIFT)),
    ("bad finale", PREP, run(("family", 1), ("p_camp", 0), ("a", 0), ("p_family", 1), ("a", 1), ("p_job", 1), ("a", 1), ("p_nothing", 1),
                             ("b", 5), ("nope", 4))),
    ("tired push", PREP, run(("grinders", 1), ("p_travel", 0), ("a", 450000), ("p_travel", 0), ("a", 3800), ("p_camp", 0))),
    ("finale full tank", PREP, run(("family", 2), ("p_nothing", 2), ("b", 104999), ("p_family", 0), ("b", 9000), ("p_nothing", 0),
                                   ("b", 3001), ("p_family", 1), ("b", 3001))),
    ("no scene twice", PREP, run(("family", 0), ("p_camp", 0), ("b", 0), ("p_camp", 3), ("b", 0), ("p_job", 0), ("b", 0), ("p_camp", 6),
                                 ("b", 0), ("gym", 0))),
]


def summary(st):
    out = json.loads(json.dumps(st))
    out.pop("max_energy", None)
    if out.get("pending"):
        out["pending"].pop("act", None)
        for o in out["pending"]["options"]:
            o.pop("act", None)
    return out


def parity_cases():
    c = fixture_content()
    return c, [{"name": name, "player": p, "run": r, "season": 2026, "focus": list(SHOOT), "fill": FILL,
                "expect": summary(summer.replay(c, p, r, 2026, SHOOT, FILL))} for name, p, r in CASES]


def filled_cases():
    """The engine's own fill for unfinished runs, played through play() so the page code is checked on it too."""
    c = fixture_content()
    out = []
    for name, p, r in (("filled from week 2", PREP, CASES[7][2]), ("filled no-show", PRO, None), ("filled at finale", PREP, CASES[9][2])):
        band = summer.band_of(p)
        picks = summer.filled_picks(c, band, summer.stored_picks(r, 2026, 10), "seed", 2026, p["id"])
        out.append({"name": name, "band": band, "picks": picks, "focus": list(SHOOT), "fill": FILL,
                    "expect": summary(summer.play(c, band, picks, SHOOT, FILL))})
    return out


def test_parity_fixture_matches_the_engine():
    c, cases = parity_cases()
    data = {"note": "Written by engine/tests/test_summer.py (SUMMER_PARITY_WRITE=1). web/js/me/summer.test.mjs checks the same.",
            "content": c, "cases": cases, "filled": filled_cases()}
    if os.environ.get("SUMMER_PARITY_WRITE") or not FIXTURE.exists():
        FIXTURE.parent.mkdir(exist_ok=True)
        FIXTURE.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    saved = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert saved["content"] == c, "fixture content drifted, rerun with SUMMER_PARITY_WRITE=1"
    for want, got in zip(saved["cases"], cases):
        assert want == got, f"engine no longer matches the parity fixture: {got['name']}"
    assert len(saved["cases"]) == len(cases) and saved["filled"] == filled_cases()
    assert all(not x["expect"]["planned"] and x["expect"]["done"] for x in saved["filled"])


def by_name(name):
    return next(x for x in parity_cases()[1] if x["name"] == name)["expect"]


def test_fixture_cases_cover_the_rules():
    tired = by_name("tired weeks")
    assert [w["tired"] for w in tired["weeks"]] == [False, True, True, True] and tired["weeks"][1]["grade"] == "bust"
    assert tired["weeks"][1]["odds"][0] == 0 and "tired line" in tired["weeks"][1]["text"] and "tired" not in tired["weeks"][2]["text"]
    assert [w["energy"] for w in tired["weeks"]] == [0, 0, 0, 0] and tired["finale"]["pick"] == "dinner" and tired["energy"] == 1
    rep = by_name("repeat and fresh")
    assert [w["repeat"] for w in rep["weeks"]] == [False, True, False, True]
    assert any(e["id"] == "fresh" for e in rep["end"]) and rep["finale"]["pick"] == "swing"
    bad = by_name("invalid choices")
    assert bad["crew"] == "family" and [w["activity"] for w in bad["weeks"]][:2] == ["p_camp", "p_camp"]
    assert [w["twist"]["pick"] for w in bad["weeks"]][:2] == ["b", "b"] and bad["finale"]["swapped"] and bad["done"] and bad["planned"]
    assert bad["weeks"][0]["twist"]["index"] == 4 % 3, "a swapped choice keeps its stored roll"
    assert by_name("partial at twist")["pending"]["kind"] == "twist" and by_name("partial at activity")["pending"]["kind"] == "activity"
    assert by_name("at finale")["pending"]["kind"] == "finale" and len(by_name("at finale")["pending"]["options"]) == 3
    assert by_name("no run")["pending"]["kind"] == "crew" and by_name("old season")["step"] == 0
    pro = by_name("pro no finale")
    assert pro["done"] and pro["step"] == 9 and pro["finale"] is None and pro["planned"]
    for name in ("full grinders", "fun crew", "jerkoffs"):
        st = by_name(name)
        assert st["done"] and st["planned"] and len(st["weeks"]) == 4 and st["finale"]
    full = by_name("full grinders")
    assert full["finale"]["effects"] == {"ratings": {"3pShot": 1}, "trust": 1} and "Coach Hale" in full["finale"]["text"]
    assert full["weeks"][0]["twist"]["index"] == 17 % 3 and full["weeks"][0]["name"] == "P_Camp in Wheel City"


def test_odds_are_exact_integers():
    c = fixture_content()
    acts, crews = {a["id"]: a for a in c["activities"]}, summer.crews(c)
    o = lambda aid, crew, energy, repeat=False, edge=0: [summer.odds_bp(acts[aid], crews[crew], energy, repeat, edge)[g] for g in summer.GRADES]
    assert o("p_travel", "family", 3) == [3000, 5000, 2000]
    assert o("p_travel", "family", 1) == [0, 3500, 6500] and summer.odds_bp(acts["p_travel"], crews["family"], 1, False)["tired"]
    assert o("p_travel", "family", 3, True) == [1500, 5000, 3500], "repeat halves great and adds bust"
    assert o("p_camp", "family", 5) == [4000, 4000, 2000] and o("p_camp", "family", 1) == [2000, 6000, 2000], "energy moves work"
    assert o("p_job", "family", 1) == [3500, 5500, 1000], "energy does not move life"
    assert o("p_travel", "grinders", 3) == [4500, 3500, 2000] and o("p_nothing", "grinders", 3) == [3000, 3500, 3500]
    assert o("p_family", "family", 3) == [5500, 3500, 1000]
    assert o("p_job", "fun", 3) == [5000, 4000, 1000] and o("p_camp", "fun", 3) == [3000, 4000, 3000]
    assert o("p_nothing", "jerkoffs", 3) == [6000, 2000, 2000] and o("p_camp", "jerkoffs", 3) == [3000, 3000, 4000]
    assert o("p_camp", "family", 3, edge=-0.1) == [2000, 6000, 2000] and o("p_camp", "family", 3, edge=0.15) == [4500, 3500, 2000]
    assert o("p_camp", "jerkoffs", 0, True, -0.1) == [0, 250, 9750], "a tired week: a bad option moves fine to bust"
    assert summer.bp(-0.15) == -1500 and summer.bp(0.35) == 3500 and summer.bp(-0.00005) == -1 and summer.bp(None) == 0
    assert summer.percent({"great": 1, "fine": 1, "bust": 1, "total": 3}) == [33, 33, 33]
    assert summer.percent({"great": 1, "fine": 2, "bust": 5, "total": 8}) == [13, 25, 63]


def test_grade_boundaries():
    o = {"great": 3000, "fine": 5000, "bust": 2000, "total": 10000}
    assert [summer.grade_of(o, r) for r in (0, 2999, 3000, 7999, 8000, 9999, 12999)] == ["great", "great", "fine", "fine", "bust", "bust", "great"]
    o = {"great": 0, "fine": 2500, "bust": 7500, "total": 10000}
    assert summer.grade_of(o, 0) == "fine" and summer.grade_of(o, 2500) == "bust"


def test_energy_clamps_between_zero_and_max():
    c = fixture_content()
    rest = summer.replay(c, PREP, run(("family", 0), *[x for _ in range(4) for x in (("p_nothing", 0), ("b", 9999))]), 2026)
    assert [w["energy"] for w in rest["weeks"]] == [5, 5, 5, 5]
    grind = summer.replay(c, PREP, run(("family", 0), *[x for _ in range(4) for x in (("p_travel", 0), ("a", 9999))]), 2026)
    assert [w["energy"] for w in grind["weeks"]] == [0, 0, 0, 0] and [w["tired"] for w in grind["weeks"]] == [False, True, True, True]


def test_partial_run_is_filled_with_defaults():
    c = fixture_content()
    j = summer.resolve(c, dict(PREP, last_focus="shooting"), run(("fun", 1), ("p_travel", 2), ("a", 3)), 2026, "seed", TRAINING, FILL)
    assert j["crew"] == "fun" and [w["activity"] for w in j["weeks"]] == ["p_travel", "p_family", "p_job", "p_nothing"]
    assert [w["twist"]["pick"] for w in j["weeks"]] == ["a", "b", "b", "b"] and j["finale"] is None
    assert not j["planned"] and j["end"][0]["id"] == "partial"
    again = summer.resolve(c, dict(PREP, last_focus="shooting"), run(("fun", 1), ("p_travel", 2), ("a", 3)), 2026, "seed", TRAINING, FILL)
    assert again == j, "filled rolls come from the seed"
    shown = summer.replay(c, PREP, run(("fun", 1), ("p_travel", 2), ("a", 3)), 2026, SHOOT, FILL)
    assert shown["weeks"][0] == j["weeks"][0], "what he saw is what he gets"
    full = summer.resolve(c, dict(PREP), CASES[0][2], 2026, "seed", TRAINING, FILL)
    assert full["planned"] and not any(e["id"] == "unplanned" for e in full["end"]) and full["finale"]["pick"] == "gym"


def test_no_run_plays_the_default_summer():
    c = fixture_content()
    for r in (None, {"season": 2025, "picks": []}, {"season": 2026, "picks": "junk"}, {"season": 2026, "picks": [None, 5, {"r": -3}]}):
        j = summer.resolve(c, dict(PREP), r, 2026, "seed", TRAINING, FILL)
        stored = isinstance(r, dict) and r.get("season") == 2026 and isinstance(r.get("picks"), list) and r["picks"]
        assert j["crew"] == "family" and len(j["weeks"]) == 4 and not j["planned"]
        assert j["end"][0]["id"] == ("partial" if stored else "unplanned"), "stored junk picks still count as his"
        if r is None or r.get("picks") == []:
            assert [w["activity"] for w in j["weeks"]] == c["default"]["weeks"]["prep"]


def test_twist_effects_add_to_the_week():
    c = fixture_content()
    st = summer.replay(c, PREP, run(("family", 0), ("p_job", 2), ("b", 0)), 2026)
    w = st["weeks"][0]
    assert w["twist"]["effects"] == {"points": 2} and w["effects"]["points"] == 12 + 2 and w["grade"] == "great"


def test_repeats_and_empty_tanks_really_cost():
    o = {"tired": True}
    assert summer.week_effects({"focus": 1, "points": 4, "morale": -2, "trust": 1}, o, "bust", False, False, SHOOT) == {"morale": -2}
    assert summer.week_effects({"ratings": {"Stamina": 1}, "morale": -2}, {"tired": False}, "bust", False, False, SHOOT) == {"ratings": {"Stamina": 1}, "morale": -2}
    assert summer.week_effects({"points": 15, "fans": 61, "morale": 3}, {"tired": False}, "great", True, False, SHOOT) == {"points": 7, "fans": 30, "morale": 3}
    assert summer.week_effects({"points": 1}, {"tired": False}, "fine", True, False, SHOOT) == {}
    c = fixture_content()
    jobs = summer.replay(c, PREP, run(("family", 0), ("p_job", 2), ("b", 0), ("p_job", 1), ("b", 0)), 2026)
    assert [w["effects"]["points"] for w in jobs["weeks"]] == [14, 6], "a repeat week pays half"
    assert jobs["weeks"][1]["effects"]["fans"] == 10 // 2 + 10, "twist fans stay whole"


def test_weeks_he_never_played_are_busts():
    c = fixture_content()
    j = summer.resolve(c, dict(PREP), None, 2026, "seed", TRAINING, FILL)
    assert all(w["away"] and w["grade"] == "bust" and w["odds"] == [0, 0, 100] for w in j["weeks"])
    assert not any(e["id"] == "variety" for e in j["end"]), "the full summer bonus is for weeks he played"
    for w in j["weeks"]:
        grade = {k: v for k, v in c["activities"][[a["id"] for a in c["activities"]].index(w["activity"])]["grades"]["bust"]["effects"].items() if v < 0}
        assert w["effects"] == summer.add(dict(grade), w["twist"]["effects"])


def test_focus_becomes_his_own_ratings():
    p = {"last_focus": "shooting"}
    names = summer.focus_ratings(p, TRAINING)
    assert summer.concrete({"focus": 2, "fans": 30, "morale": 0}, names) == {"fans": 30, "ratings": {"3pShot": 1, "JumpShot": 1}}
    assert summer.concrete({"focus": 1}, summer.focus_ratings({}, TRAINING)) == {"ratings": {"JumpShot": 1}}
    listed = {"focuses": [{"id": "shooting", "ratings": ["3pShot"]}]}
    assert summer.focus_ratings(p, listed) == ("3pShot",)


def friend(**kw):
    base = {"id": "p1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep", "age": 15, "team": "WET",
            "ratings": {"Strength": 40, "JumpShot": 40, "3pShot": 40, "FtShot": 40}, "morale": 50, "fans": 100, "points": 5,
            "last_focus": "shooting", "trust": 50, "height": 74}
    return dict(base, **kw)


def test_apply_gives_exactly_the_journal():
    c, p = fixture_content(), friend()
    j = summer.resolve(c, p, CASES[4][2], 2026, "seed", TRAINING)
    start = json.loads(json.dumps(p))
    entries = summer.apply(p, j)
    t = j["totals"]
    assert p["morale"] == start["morale"] + t.get("morale", 0) and p["fans"] == start["fans"] + t.get("fans", 0)
    for name, n in t.get("ratings", {}).items():
        assert p["ratings"][name] == start["ratings"].get(name, 50) + n
    assert p["trust"] == 50 + t.get("trust", 0)
    assert sum(e["amount"] for e in entries) == t.get("points", 0) and p["summer"] == j


def test_offseason_step_runs_once_and_defaults_the_no_shows():
    c = fixture_content()
    player = friend(summer_run=CASES[0][2])
    ghost = friend(id="p2", name="Tom Goldman")
    cpu = {"id": "c1", "name": "CPU", "friend": False, "status": "active", "level": "prep", "age": 15, "ratings": {}}
    uni = {"calendar": {"season": 2026}, "players": {"p1": player, "p2": ghost, "c1": cpu}, "ledger": {}}
    cfg = prog.ProgressionConfig(seed="s", training=TRAINING, summer=c)
    assert "summer" not in cfg.fingerprint() and prog.STEP_NAMES[0] == "summer"
    assert summer.step_summer(uni, cfg) == {"friends": 2}
    assert player["summer"]["planned"] and player["summer"]["finale"]["pick"] == "gym"
    assert not ghost["summer"]["planned"] and ghost["summer"]["end"][0]["id"] == "unplanned" and "summer" not in cpu
    assert player["points"] == 5 + player["summer"]["totals"].get("points", 0)
    assert len([e for e in uni["events"] if e["type"] == "summer_done"]) == 2
    before = json.dumps(uni, sort_keys=True)
    assert summer.step_summer(uni, cfg) == {"friends": 0} and json.dumps(uni, sort_keys=True) == before
    assert summer.step_summer(uni, prog.ProgressionConfig()) == {"skipped": True}


def test_points_are_never_negative():
    c = fixture_content()
    rng = random.Random(7)
    for n in range(400):
        p = dict(PREP if n % 2 else PRO, id=f"p{n}")
        band = summer.band_of(p)
        ids = [a["id"] for a in summer.menu(c, band)] + ["junk"]
        picks = [(rng.choice([x["id"] for x in c["crews"]]), rng.randrange(10**6))]
        for _ in range(4):
            picks += [(rng.choice(ids), rng.randrange(10**6)), (rng.choice("abx"), rng.randrange(10**6))]
        picks.append((rng.choice(["gym", "dinner", "swing", "nope"]), rng.randrange(10**6)))
        j = summer.resolve(c, p, run(*picks[:rng.randrange(11)]), 2026, "s", TRAINING)
        assert j["totals"].get("points", 0) >= 0 and all(w["effects"].get("points", 0) >= 0 for w in j["weeks"])
        assert all(0 <= w["energy"] <= 5 for w in j["weeks"]) and summer.apply(dict(friend(), id=p["id"]), j) is not None


def test_real_content_resolves_for_every_band():
    data = json.loads((Path(__file__).resolve().parents[2] / "content" / "summer.json").read_text(encoding="utf-8"))
    for p in (friend(), friend(level="college", age=20), friend(level="pro", age=25), friend(level="pro", age=33)):
        band = summer.band_of(p)
        for crew in summer.crews(data):
            for a in summer.menu(data, p):
                picks = [(crew, 5)] + [x for _ in range(4) for x in ((a["id"], 7), ("a", 4242))]
                if summer.finales_for(data, band):
                    picks.append((summer.finales_for(data, band)[0]["options"][0]["id"], 1))
                j = summer.resolve(data, p, run(*picks), 2026, "x", TRAINING, {"city": "Wheel City", "coach": "Coach Hale"})
                assert len(j["weeks"]) == 4 and j["planned"] and "{" not in j["weeks"][0]["name"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("summer tests ok")
