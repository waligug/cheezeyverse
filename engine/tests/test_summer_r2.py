"""Your Summer, second review: frozen inputs, fans in the split, honest options and lines, scaled rating gains."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cv.season import fans, summer  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.store import rows  # noqa: E402
from test_summer import CASES, FILL, PREP, SHOOT, fixture_content, friend, run  # noqa: E402

TRAINING = {"focuses": {"shooting": {"ratings": ["3pShot", "JumpShot", "FtShot"]}, "passing": {"ratings": ["Passing", "Handling"]}}}
REAL = json.loads((Path(__file__).resolve().parents[2] / "content" / "summer.json").read_text(encoding="utf-8"))
LOW = {k: 45 for k in ("3pShot", "JumpShot", "FtShot", "Passing", "Handling", "Strength", "Stamina", "Quickness")}


def frozen(r, **kw):
    return dict(r, **{"rules": summer.RULES, "math": None, "replay": summer.REPLAY, "focus_ratings": None, **kw})


def test_focus_is_frozen_with_the_run():
    """Finding 4: changing the training focus after a reveal must not move the gains."""
    c = fixture_content()
    r = frozen(CASES[0][2], focus="shooting", level="prep")
    a = summer.resolve(c, friend(last_focus="shooting"), r, 2026, "s", TRAINING, FILL)
    b = summer.resolve(c, friend(last_focus="passing", week={"focus": "passing"}), r, 2026, "s", TRAINING, FILL)
    assert a["weeks"] == b["weeks"] and a["finale"] == b["finale"] and a["totals"] == b["totals"]
    assert "Handling" not in a["totals"].get("ratings", {}) and "3pShot" in a["totals"]["ratings"]


def test_level_is_frozen_with_the_run():
    c = fixture_content()
    r = frozen(CASES[12][2], level="pro")
    assert summer.resolve(c, dict(friend(), level="pro", age=25), r, 2026, "s", TRAINING)["band"] == "pro"
    assert summer.resolve(c, dict(friend(), level="college", age=25), r, 2026, "s", TRAINING)["band"] == "pro", "the frozen level wins"


def test_invalid_finale_falls_back_and_says_so():
    c = fixture_content()
    picks = [(p["c"], p["r"]) for p in CASES[0][2]["picks"][:9]] + [("zzz", 77)]
    st = summer.replay(c, PREP, run(*picks), 2026, SHOOT, FILL)
    assert st["finale"] is not None and st["finale"]["swapped"] and st["finale"]["pick"] in ("gym", "dinner", "swing")
    assert st["planned"]
    ok = summer.replay(c, PREP, CASES[0][2], 2026, SHOOT, FILL)
    assert "swapped" not in ok["finale"]


def test_content_version_mismatch_is_in_the_journal():
    c = dict(fixture_content(), version=3)
    j = summer.resolve(c, friend(), frozen(CASES[0][2], version=2), 2026, "s", TRAINING)
    assert j["version"] == 3 and j["content_changed"]
    assert not summer.resolve(c, friend(), frozen(CASES[0][2], version=3), 2026, "s", TRAINING)["content_changed"]


def test_tired_edge_moves_bust_to_fine():
    """Finding 9: a positive edge on a tired week used to go straight to bust."""
    c = fixture_content()
    act, crew = {a["id"]: a for a in c["activities"]}["p_travel"], summer.crews(c)["grinders"]
    up, flat, down = (summer.odds_bp(act, crew, 0, False, e) for e in (0.15, 0, -0.1))
    assert up["tired"] and up["great"] == 0
    assert up["fine"] > flat["fine"] > down["fine"] and up["bust"] < flat["bust"] < down["bust"]


def test_twist_options_show_their_real_energy():
    c = fixture_content()
    st = summer.replay(c, PREP, run(("family", 0), ("p_nothing", 0), ("b", 0), ("p_nothing", 0)), 2026)
    p = st["pending"]
    assert st["energy"] == 5 and p["kind"] == "twist"
    assert all(o["gain"] == o["after"] - 5 for o in p["options"]), "full tank: an option that gives energy gives nothing"


def test_finale_options_preview_real_changes():
    c = fixture_content()
    st = summer.replay(c, PREP, run(*[(p["c"], p["r"]) for p in CASES[0][2]["picks"][:9]]), 2026, SHOOT, FILL)
    p = st["pending"]
    assert p["kind"] == "finale"
    for o in p["options"]:
        assert "focus" not in o["effects"] and o["gain"] == o["after"] - st["energy"]
        assert isinstance(o["ends"], list)
        assert all(e["id"] in ("fresh", "cooked") for e in o["ends"])


def test_no_show_earns_nothing_positive():
    c = fixture_content()
    for band_player in (PREP, dict(PREP, level="pro", age=25, id="p9")):
        j = summer.resolve(c, dict(friend(), **band_player), None, 2026, "seed", TRAINING, FILL)
        t = j["totals"]
        assert not t.get("ratings") and t.get("points", 0) == 0 and t.get("fans", 0) == 0
        assert t.get("morale", 0) <= 0 and t.get("trust", 0) <= 0, t
        assert all(e["id"] not in ("crew", "fresh", "variety") or not any(v > 0 for v in e["effects"].values()) for e in j["end"])


def test_partial_run_gets_its_own_ending():
    c = fixture_content()
    j = summer.resolve(c, friend(), run(("fun", 1), ("p_travel", 2), ("a", 3)), 2026, "seed", TRAINING, FILL)
    assert j["end"][0]["id"] == "partial" and "partial" in j["end"][0]["text"]
    nine = summer.resolve(c, friend(), run(*[(p["c"], p["r"]) for p in CASES[0][2]["picks"][:9]]), 2026, "seed", TRAINING, FILL)
    assert nine["end"][0]["id"] == "partial"
    none = summer.resolve(c, friend(), None, 2026, "seed", TRAINING, FILL)
    assert none["end"][0]["id"] == "unplanned"


def test_variety_means_what_it_says():
    c = fixture_content()
    lazy = run(("family", 0), ("p_job", 1), ("b", 5000), ("p_family", 1), ("b", 5000), ("p_nothing", 1), ("b", 5000),
               ("p_nothing", 1), ("b", 5000), ("dinner", 1))
    assert not any(e["id"] == "variety" for e in summer.replay(c, PREP, lazy, 2026)["end"]), "no work and a repeat"
    full = run(("family", 0), ("p_camp", 1), ("b", 5000), ("p_family", 1), ("b", 5000), ("p_job", 1), ("b", 5000),
               ("p_nothing", 1), ("b", 5000), ("dinner", 1))
    assert any(e["id"] == "variety" for e in summer.replay(c, PREP, full, 2026)["end"])


def test_rating_gains_scale_with_age_and_rating():
    """Original finding 9: whole unscaled rating points, even for veterans at high ratings."""
    c = fixture_content()
    work = run(("grinders", 0), *[x for aid in ("x_body", "x_family", "x_body", "x_nothing") for x in ((aid, 1), ("a", 0))])
    young = summer.resolve(c, dict(friend(), level="pro", age=24, ratings=dict(LOW)), work, 2026, "s", TRAINING)
    old = summer.resolve(c, dict(friend(), level="pro", age=33, ratings={k: 88 for k in LOW}), work, 2026, "s", TRAINING)
    gain = lambda j: sum(j["totals"].get("ratings", {}).values())
    assert gain(young) > gain(old) >= 1, (gain(young), gain(old))
    assert any(w.get("capped") for w in old["weeks"]), "the journal says which points the summer could not pay"


def test_rating_gains_have_a_summer_cap():
    c = fixture_content()
    great = {"ratings": {"Stamina": 3, "Strength": 3}}
    c["activities"] = [dict(a, grades=dict(a["grades"], great=dict(a["grades"]["great"], effects=great)), odds=[1, 0, 0])
                       if a["id"] == "x_body" else a for a in c["activities"]]
    r = run(("grinders", 0), *[x for _ in range(4) for x in (("x_body", 1), ("b", 0))])
    j = summer.resolve(c, dict(friend(), level="pro", age=22, ratings=dict(LOW)), r, 2026, "s", TRAINING)
    cap = c["growth"]["budget"] // summer.BP
    assert sum(j["totals"]["ratings"].values()) <= cap


def test_scaled_gains_use_the_frozen_ratings():
    c = fixture_content()
    work = run(("grinders", 0), *[x for aid in ("x_body", "x_family", "x_body", "x_nothing") for x in ((aid, 1), ("a", 0))])
    a = summer.resolve(c, dict(friend(), level="pro", age=24, ratings=dict(LOW)), frozen(work, ratings={k: 88 for k in LOW}), 2026, "s", TRAINING)
    b = summer.resolve(c, dict(friend(), level="pro", age=24, ratings={k: 88 for k in LOW}), work, 2026, "s", TRAINING)
    assert a["totals"] == b["totals"]


def test_summer_fans_land_in_the_split_and_the_log():
    """Finding 7: fans paid by the summer were missing from home/local/national and the offseason fan log."""
    c = fixture_content()
    p = friend(summer_run=CASES[3][2], fans=3556, fan_split={"home": 1200, "local": 1800, "national": 556}, db_id="d1")
    uni = {"calendar": {"season": 2026}, "players": {"p1": p}, "ledger": {}, "fans_v2": True}
    fans.state(p)["pending"] = [{"sim_id": "s9", "season": 2026, "level": "prep", "team": "WET", "total": 3556,
                                 "split": dict(p["fan_split"]), "sources": {"games": 40}, "moments": []}]
    fans.state(p)["last_sim"] = "s9"
    summer.step_summer(uni, prog.ProgressionConfig(seed="s", training=TRAINING, summer=c))
    paid = p["summer"]["totals"].get("fans", 0)
    assert paid > 0 and p["fans"] == 3556 + paid
    up = rows.player_update(p)
    assert up["fans"] == sum(up["fan_split"].values()), "every outbound row: total equals the split"
    row = fans.state(p)["pending"][-1]
    assert row["sources"]["summer"] == paid and row["total"] == p["fans"] and sum(row["split"].values()) == row["total"]


def test_every_outbound_row_adds_up_after_random_summers():
    c = fixture_content()
    rng = random.Random(11)
    for n in range(200):
        start = rng.randrange(0, 5000)
        home = rng.randrange(0, start + 1)
        p = friend(id=f"p{n}", db_id=f"d{n}", fans=start, fan_split={"home": home, "local": start - home, "national": 0},
                   summer_run=rng.choice([None, CASES[0][2], CASES[3][2], CASES[4][2], CASES[7][2]]))
        uni = {"calendar": {"season": 2026}, "players": {p["id"]: p}, "ledger": {}, "fans_v2": True}
        summer.step_summer(uni, prog.ProgressionConfig(seed=f"s{n}", training=TRAINING, summer=c))
        up = rows.player_update(p)
        assert up["fans"] == sum(up["fan_split"].values()) and min(up["fan_split"].values()) >= 0


def test_real_content_lines_fit_their_week():
    """Finding 9: zero-pay weeks must not say he got paid, mascots must match, named drills pay what they name."""
    import subprocess
    out = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve().parents[2] / "content" / "summer_check.py")],
                         capture_output=True, text=True)
    assert out.stdout.strip().endswith("0 problems"), out.stdout[-600:]
    acts = {a["id"]: a for a in REAL["activities"]}
    assert all(acts[k].get("tired_lines") for k in ("p_job", "c_intern", "x_tour"))
    assert REAL["endings"]["partial"]["lines"] and REAL["away_lines"] and REAL["endings"]["variety"]["need"] == "work"


def test_away_weeks_read_the_away_lines():
    c = dict(fixture_content(), away_lines=["You were not there and nothing came of it."])
    j = summer.resolve(c, friend(), None, 2026, "seed", TRAINING, FILL)
    assert all(w["text"] == "You were not there and nothing came of it." for w in j["weeks"])


def test_same_activity_gets_a_new_twist():
    """Video review: the same breakfast scene twice in a row."""
    c = fixture_content()
    st = summer.replay(c, PREP, run(("family", 0), ("p_camp", 4), ("b", 1), ("p_camp", 7), ("b", 1), ("p_camp", 2)), 2026)
    assert [w["twist"]["index"] for w in st["weeks"]] == [1, 2] and st["pending"]["index"] == 0
    other = summer.replay(c, PREP, run(("family", 0), ("p_camp", 4), ("b", 1), ("p_job", 4)), 2026)
    assert other["pending"]["index"] == 1, "a different activity keeps its own roll"


def test_player_page_carries_the_band_the_engine_will_use():
    """Finding 4: the page must not guess a pro's age. The exporter publishes the engine's band and age."""
    import tempfile
    from types import SimpleNamespace
    from cv.adapters.exporter import SiteExporter
    from cv.export import IdMap
    from cv.export.writer import read_json, write_json
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ids = IdMap(tmp / "player_ids.json")
        ids.entries[ids.key("pro", 7, "Old Hoss")] = "p3"
        ids.dirty = True
        ids.save()
        write_json(tmp / "out" / "players" / "p3.json", {"id": "p3", "age": 29})
        vet = dict(friend(id="p3", name="Old Hoss", level="pro", age=31), depth={})
        ex = object.__new__(SiteExporter)
        ex.hub = SimpleNamespace(uni={"players": {"p3": vet}}, seed="s")
        roster = {"team_name": "X", "w": 1, "l": 1, "players": [{"fbpb_id": 7, "name": "Old Hoss", "season": {"mpg": 30.0, "gs": 1, "gp": 2}}]}
        ex._depth([SimpleNamespace(key="pro", rosters={"X": roster})], tmp / "out", tmp)
        page = read_json(tmp / "out" / "players" / "p3.json")
        assert page["summer_band"] == "vet" and page["summer_age"] == 31, page


if __name__ == "__main__":
    bad = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                bad += 1
                print("FAIL", name, type(e).__name__, str(e)[:160])
    print("summer r2 tests", "ok" if not bad else f"{bad} failed")
    sys.exit(1 if bad else 0)
