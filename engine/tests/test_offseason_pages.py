"""Straight after the offseason sim (no box sources yet) each friend's page shows what the engine settled."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_zengm as z  # noqa: E402
import zfakes  # noqa: E402
from cv.season import cards, moves, summer, traits, trust  # noqa: E402

NEW_DB = "12345678" + z.e2e.FRIEND_DB_ID[8:]
PICKS = ["fun", "p_job", "a", "p_friends", "a", "p_travel", "a", "p_family", "a", "wash"]


def runner():
    folder = os.environ.get("CV_SIM_DIR")
    if folder and (Path(folder) / "dist" / "run.mjs").exists():
        from cv.zengm.sim import NodeRunner
        return NodeRunner(folder)
    print("note: CV_SIM_DIR has no built runner, using the fake one")
    return zfakes.FakeRunner()


def read(cfg, name):
    return json.loads((cfg.web_data_dir / "players" / name).read_text())


def run_to_offseason(mode=None):
    """Plays to the offseason sim and runs it. mode: promote, transfer, new (a friend seated just before it) or teamless."""
    cfg, h, g, svc, clock = z.setup(runner())
    g.settings_data.update(moves_enabled=True, fans_v2_enabled=True)
    db = z.e2e.FRIEND_DB_ID
    for _ in range(12):
        nxt = next((v for v in g.sims.values() if v["status"] == "scheduled"), {})
        if nxt.get("kind") == "offseason":
            served = h.content.get("summer") or {}
            g.players[db]["summer_run"] = dict(season=nxt["season"], sim_id=nxt["id"], level="prep", version=served.get("version", 2),
                                               ratings=g.players[db]["ratings"], focus="shooting",
                                               picks=[dict(c=a, r=0) for a in PICKS], rules=summer.RULES, math=served.get("math"),
                                               replay=summer.REPLAY, focus_ratings=None)  # the build a run stores
            f = z.e2e.friend(h)
            if mode == "promote":
                f["class_year"], f["age"] = 4, 17
            if mode == "teamless":
                f["team"] = None
            if mode == "teamless_senior":
                f.update(class_year=4, age=17, team=None)
            if mode == "new":
                g.players[NEW_DB] = dict(z.e2e.friend_row(), id=NEW_DB, first_name="New")
                g.balances[NEW_DB] = 0
            if mode == "transfer":
                target = next(k for k, v in h.uni["teams"].items() if v["league"] == "prep" and k != f["team"])
                g.moves[99] = dict(id=99, player_id=db, level="prep", kind="transfer", season=nxt["season"],
                                   status="offered", pick=target)
                moves.sync_requests(h.uni, [g.moves[99]])
                h.uni["move_requests"][f["id"]].update(status="offered", pushed="offered", offers_pushed=True,
                                                       offers=[dict(team=target, would_be=3)])
            h.save()
        code = z.e2e.run_once(svc, h, g, clock)
        if nxt.get("kind") == "offseason":
            return cfg, h, g, svc, clock, nxt, code
        assert code == 0, z.e2e.LOG[-3:]
    raise AssertionError("never reached the offseason")


def check_page(cfg, h, f, played):
    season = h.uni["calendar"]["season"]
    page = read(cfg, f["id"] + ".json")
    assert page["summer"]["season"] == played["season"] == f["summer"]["season"], page.get("summer")
    coach = dict(trust.public(f), name=trust.coach_name(h.seed, f["team"]))
    coach.pop("card_room", None)
    room = json.loads(json.dumps(cards.budget_view(f, season, h.content["training"])))
    assert page["card_room"] == room and room["season"] == season, (page["card_room"], room)
    assert page["coach"].pop("card_room") == room, "the coach block warns with this season's room"
    assert page["coach"] == json.loads(json.dumps(coach)), (page["coach"], coach)
    assert page["level"] == f["level"] and page["team"] == f["team"], (page["level"], page["team"], f["level"], f["team"])
    assert page["traits"] == json.loads(json.dumps(traits.public(f)))
    assert page["current"]["season"] == season and page["current"]["gp"] == 0, page["current"]
    entry = [e for e in read(cfg, "index.json")["players"] if e["id"] == f["id"]]
    assert len(entry) == 1 and (entry[0]["level"], entry[0]["team"]) == (f["level"], f["team"]), entry
    return page


def check(mode=None):
    cfg, h, g, svc, clock, played, code = run_to_offseason(mode)
    assert code == 0, z.e2e.LOG[-3:]
    f, season = z.e2e.friend(h), h.uni["calendar"]["season"]
    assert h.uni["calendar"]["phase"] == "preseason" and season == played["season"] + 1
    page = check_page(cfg, h, f, played)
    old = [s for s in page["seasons"] if s["season"] == played["season"]]
    assert old and old[0]["gp"] > 0, "the finished season stays as history"
    assert page["game_log"]["rows"], "the finished season's games stay"
    assert page["depth"]["tier_name"] == "Not set yet" and page["depth"]["minutes_rank"] is None, page["depth"]
    assert page["depth"]["season"] == season and page["depth"]["team"] == f["team"], page["depth"]
    return cfg, h, f, played


def test_offseason_publishes_the_settled_friend():
    check()


def test_offseason_publishes_a_promotion():
    _, _, f, _ = check("promote")
    assert f["level"] == "college", f["level"]


def test_offseason_publishes_a_transfer():
    _, h, f, played = check("transfer")
    assert h.uni["move_requests"][f["id"]]["status"] == "moved" and f["team"] != "LIN", f["team"]


def test_offseason_publishes_a_newcomer_without_an_old_page():
    cfg, h, f, played = check("new")
    new = next(p for p in h.uni["players"].values() if p.get("db_id") == NEW_DB)
    assert new.get("status") == "active" and new.get("team"), (new.get("status"), new.get("team"))
    page = check_page(cfg, h, new, played)
    assert page["friend"] and page["name"] == new["name"] and page["seasons"] == [] and page["depth"]["minutes_rank"] is None


def test_a_teamless_friend_stops_the_offseason_before_the_claim():
    cfg, h, g, svc, clock, played, code = run_to_offseason("teamless")
    assert code != 0
    said = " ".join(map(str, z.e2e.LOG[-4:]))
    assert "p_3f98e277" in said and "no team" in said, said
    assert g.sims[played["id"]]["status"] == "scheduled", "nothing was claimed"
    assert not any(k.startswith("offseason:") for k in h.uni.get("journal", {})), "the offseason did not start"
    z.e2e.friend(h)["team"] = "LIN"
    h.save()
    assert z.e2e.run_once(svc, h, g, clock) == 0, z.e2e.LOG[-3:]
    assert g.sims[played["id"]]["status"] == "done"


def test_a_teamless_senior_is_not_stopped_because_placement_seats_him():
    cfg, h, g, svc, clock, played, code = run_to_offseason("teamless_senior")
    assert code == 0, z.e2e.LOG[-3:]
    f = z.e2e.friend(h)
    assert f["level"] == "college" and f["team"] in h.uni["teams"], (f["level"], f["team"])
    assert read(cfg, f["id"] + ".json")["team"] == f["team"]


def test_no_team_is_published_as_no_team():
    import tempfile
    from types import SimpleNamespace
    from cv.adapters.exporter import SiteExporter
    from cv.export.writer import write_json
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        old = {"id": "p_1", "name": "Gone Guy", "friend": True, "level": "prep", "team": "LIN", "pos": "G", "number": 4,
               "avatar": None, "current": {"season": 2030, "gp": 9, "pts": 9.0, "reb": 1.0, "ast": 1.0}, "seasons": []}
        write_json(out / "players" / "p_1.json", old)
        write_json(out / "players" / "index.json", {"players": [{"id": "p_1", "team": "LIN"}]})
        uni = {"calendar": {"season": 2031}, "players": {
            "p_1": {"id": "p_1", "name": "Gone Guy", "friend": True, "status": "retired", "level": "prep", "team": None},
            "p_2": {"id": "p_2", "name": "Not Yet", "friend": True, "status": "pending", "level": "prep", "team": None}}}
        ex = SiteExporter.__new__(SiteExporter)
        ex.hub = SimpleNamespace(seed="t")
        ex._friend_pages(out, uni)
        page = read(SimpleNamespace(web_data_dir=out), "p_1.json")
        assert page["team"] is None and page["depth"]["team"] is None and page["current"]["season"] == 2031, page
        index = read(SimpleNamespace(web_data_dir=out), "index.json")["players"]
        assert [(e["id"], e["team"]) for e in index] == [("p_1", None)], "a pending friend gets no page yet"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
