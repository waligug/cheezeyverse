"""ZenGM engine: schedule, playoffs, the source the exporter reads, and seasons through the real runner."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_e2e_fake_game as e2e  # noqa: E402
import rfakes  # noqa: E402
import zfakes  # noqa: E402
from cv.adapters import hub as hubmod  # noqa: E402
from cv.adapters.content import load_content  # noqa: E402
from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.adapters.store import EngineStore  # noqa: E402
from cv.export import load_league_folder  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.store import JsonStore, MemoryGateway  # noqa: E402
from cv.zengm import awards, playoffs, world as wd  # noqa: E402
from cv.zengm.game import ZenGMGame  # noqa: E402
from cv.zengm.mapping import sim_ratings, sim_tendencies  # noqa: E402
from cv.zengm.source import build  # noqa: E402
from cv.zengm.writer import UniWriter  # noqa: E402

TEAMS = [{"id": f"T{i}", "name": f"Town{i} Mice", "division": 1 + i % 2, "ref": str(i + 1)} for i in range(8)]


def test_round_robin_and_season_schedule():
    w = wd.new_season("prep", 2030, TEAMS, {"preseason": 14, "regular": 60})
    reg = [g for g in w["schedule"] if g["phase"] == "regular"]
    assert len(reg) == 8 * 7, "two round robins of 8 teams"
    for t in wd.team_ids(w):
        mine = [g for g in reg if t in (g["home"], g["away"])]
        assert len(mine) == 14 and sum(g["home"] == t for g in mine) == 7
        days = [g["day"] for g in mine]
        assert len(days) == len(set(days)), "nobody plays twice in a day"
    assert min(g["day"] for g in reg) == 15 and max(g["day"] for g in reg) < 75
    assert all(g["day"] < 15 for g in w["schedule"] if g["phase"] == "preseason")


def _play_out(w, phase):
    runner = zfakes.FakeRunner()
    game = ZenGMGame.__new__(ZenGMGame)
    game.runner, game.world = runner, w
    game.rosters = lambda world: {t["id"]: [({"name": f"{t['id']}p{k}"}, 1000 * int(t["id"][1:]) + k) for k in range(10)]
                                  for t in world["teams"]}
    for tid in wd.team_ids(w):
        for k in range(10):
            w["players"][str(1000 * int(tid[1:]) + k)] = {"name": f"{tid}p{k}", "pos": "G", "team": tid, "rookie": k == 9}
    import cv.zengm.game as zg
    original = zg.sim_player
    zg.sim_player = lambda p, sid: {"id": sid, "name": p["name"], "tend": {"three": 1.0}}
    try:
        while w["day"] < 300:
            game.sim_day(w, w["day"] + 1, phase(w["day"] + 1))
            w["day"] += 1
            if w["playoffs"] and w["playoffs"]["done"]:
                break
    finally:
        zg.sim_player = original
    return w


def test_playoffs_and_awards():
    w = wd.new_season("pro", 2030, TEAMS, {"preseason": 14, "regular": 60})
    w = _play_out(w, lambda day: "preseason" if day < 15 else "regular" if day < 75 else "playoffs")
    po = w["playoffs"]
    assert po["done"] and po["champion"] and [r["name"] for r in po["rounds"]] == ["Quarterfinals", "Semifinals", "Finals"]
    final = po["rounds"][-1]["series"][0]
    assert max(final["a"]["wins"], final["b"]["wins"]) == 4
    assert w["champions"][0]["season"] == 2030 and w["champions"][0]["champion"] == po["champion"]
    names = {a["award"] for a in w["season_awards"]}
    assert {"Most Valuable Player", "All-League 1st Team", "Rookie of the Year"} <= names
    assert w["weekly"], "a player of the week every 7 regular days"
    src = build(w)
    assert len(src["standings"]) == 8 and src["standings"][0]["w"] >= src["standings"][-1]["w"]
    assert src["champions"][0]["mvp"] and src["playoffs"]["rounds"][0]["series"][0]["a"]["seed"] == 1
    assert {l["key"] for l in src["leaders"]} >= {"pts", "reb", "fg_pct"}


def test_source_json_loads_like_html(tmp=None):
    w = wd.new_season("college", 2030, TEAMS, {"preseason": 14, "regular": 60})
    w = _play_out(w, lambda day: "preseason" if day < 15 else "regular" if day < 75 else "playoffs")
    folder = rfakes.temp_dir() / "html"
    folder.mkdir()
    (folder / "source.json").write_text(json.dumps(build(w)))
    src = load_league_folder(folder, "college", 2030)
    played = [g for g in src.games if g["played"]]
    assert played and played[0]["date"].year == 2030 and src.boxes[played[0]["box"]]["teams"][0]["players"]
    assert src.weekly_awards[0]["rows"][0]["date"].isoformat()
    assert src.rosters["1"]["players"][0]["grades"]["ins"]
    sid = next(iter(w["stats"]))
    w["players"][sid]["uni"] = "u1"
    w["career"] = {"u1": {**{k: 0 for k in wd.TOTALS}, "gp": 30, "pts": 600, "fgm": 200}}
    row = next(p for r in build(w)["rosters"].values() for p in r["players"] if p["fbpb_id"] == sid)
    assert row["career"]["gp"] == 30 + w["stats"][sid]["gp"] and row["career"]["fgm"] == 200 + w["stats"][sid]["fgm"]
    assert wd.add_career(w["career"], w["stats"], w["players"])["u1"]["gp"] == row["career"]["gp"]


def test_highlights_rows_and_rate_limit():
    from types import SimpleNamespace
    from cv.adapters import announce
    w = wd.new_season("pro", 2030, TEAMS, {"preseason": 14, "regular": 60})
    w = _play_out(w, lambda day: "preseason" if day < 15 else "regular" if day < 75 else "playoffs")
    gid, box = next((k, b) for k, b in w["boxes"].items() if w["results"][k]["home"] != w["results"][k]["away"])
    g = next(x for x in w["schedule"] if str(x["gid"]) == gid)
    sid = box["teams"][1]["players"][0]["sid"]
    w["highlights"] = [{"gid": int(gid), "day": g["day"], "kind": "clutch", "sids": [sid],
                        "text": "Ann Lee made a game-winning layup at the buzzer"},
                       {"gid": int(gid), "day": g["day"], "kind": "marathon", "sids": [], "text": "2 overtimes"},
                       {"gid": None, "day": g["day"], "kind": "all_star", "sids": [sid], "text": "Ann Lee won the dunk contest"}]
    rows = build(w)["highlights"]
    assert rows[0]["play"] == "a game-winning layup at the buzzer" and rows[0]["fbpb_id"] == str(sid)
    assert rows[0]["team_name"] == next(t["name"] for t in w["teams"] if t["id"] == box["teams"][1]["tid"])
    assert rows[1]["name"] == "" and rows[1]["score"] and rows[2]["contest"] == "dunk contest"
    uni = {"teams": {}, "events": []}
    pool = [dict(kind=k, league="pro", day=d, team="T1", opp="T2", phase="regular", name=f"P{d}", fbpb_id=str(d), pts=p)
            for d, (k, p) in enumerate([("big_night", 41), ("marathon", 0), ("clutch", 10), ("all_star", 0),
                                        ("big_night", 44), ("tying", 9), ("triple_double", 20)], 1)]
    pool[1]["player_id"] = "p_friend"
    announce.highlights(uni, SimpleNamespace(key="s1"), SimpleNamespace(season=2030), {"highlights": pool})
    picked = [e["payload"] for e in uni["events"]]
    assert len(picked) == announce.HIGHLIGHTS_PER_SIM and picked[0]["kind"] == "marathon", "friends first, then by weight"
    assert [p["kind"] for p in picked[1:]] == ["clutch", "triple_double"]


def test_extras():
    from cv.zengm import extras
    assert extras.rivals(TEAMS) == {"T0": "T2", "T2": "T0", "T4": "T6", "T6": "T4", "T1": "T3", "T3": "T1", "T5": "T7", "T7": "T5"}
    assert extras.style_for("T1", 2031) == extras.style_for("T1", 2032), "a coach keeps his style a few seasons"
    sp = extras.apply_nodes({"tend": {"three": 1.0}}, ["sig.logo-range", "shooter.deadeye.04", "not.a.node"])
    assert sp["tend"]["three"] == 1.25 and sp["mods"]["acc3"] == 0.05
    w = {"season": 2030, "league": "pro", "injuries": {}, "players": {"7": {"team": "T0"}}}
    w["injuries"]["7"] = inj = extras.new_injury(w, 7, 3, "pro")
    assert inj == extras.new_injury(w, 7, 3, "pro") and inj["games"] >= 1
    for gid in range(4, 4 + inj["games"]):
        extras.tick_injuries(w, {"gid": gid, "home": "T0", "away": "T1"}, None)
    assert not w["injuries"], "back after missing his games"
    assert extras.grade({"min": 36, "pts": 40, "fgm": 15, "fga": 22, "reb": 10, "ast": 6}) == "A+"
    assert extras.grade({"min": 20, "pts": 0, "fga": 9, "tov": 4}) == "F" and extras.grade({"min": 0}) == ""


def test_mapping():
    p = {"height": 84, "ratings": {"InsideScoring": 80, "Jumping": 60, "3pShot": 20}, "tendencies": {"3pUsage": 70},
         "sliders": {"post_up": 2, "pass_first": 1}, "slider_ranges": {"post_up": {"lo": -1, "hi": 2}}}
    r, t = sim_ratings(p), sim_tendencies(p)
    assert r["hgt"] == 67 and r["ins"] == 80 and r["tp"] == 20 and 0 <= min(r.values())
    assert t["three"] == 2.0 and t["post"] == 1.6 and t["shoot"] == 0.92


def real_teams(uni, cfg):
    """The e2e universe with its made-up teams swapped for the first ones in universe/teams.csv."""
    from cv.adapters.teams import team_rows
    rows, swap = team_rows(cfg.repo), {}
    for league in ("prep", "college", "pro"):
        mine = sorted(t for t, team in uni["teams"].items() if team["league"] == league)
        for old, row in zip(mine, rows[league]):
            swap[old] = row["id"]
            team = uni["teams"].pop(old)
            team.update(id=row["id"], city=row["city"], nickname=row["nickname"], name=f"{row['city']} {row['nickname']}",
                        abbr=row["id"], division=row["division"])
            uni["teams"][row["id"]] = team
        uni["slots"][league] = {swap[t]: seats for t, seats in uni["slots"][league].items()}
    for p in uni["players"].values():
        p["team"] = swap.get(p.get("team"), p.get("team"))
    return uni


def setup(runner):
    cfg = rfakes.make_config(**{"CV_ENGINE": "zengm", "CV_REGULAR_DAYS": "28", "CV_PRESEASON_DAYS": "14", "CV_PLAYOFF_DAYS": "14",
                                "CV_PUBLISH": "0"})
    hubmod.reset_hubs()
    clock = {"now": e2e.datetime(2030, 10, 1, 19, 30, tzinfo=e2e.timezone.utc)}
    gateway = MemoryGateway([e2e.friend_row()])
    hub = hubmod.install_hub(cfg, hubmod.Hub(cfg, kv=JsonStore(cfg.data_dir / "store"), gateway=gateway,
                                             content=load_content(cfg.repo), clock=lambda: clock["now"]))
    gateway.nodes[e2e.FRIEND_DB_ID] = {n["id"] for n in hub.content["raw_tree"]["nodes"] if n["level"] == "prep" and n["path"] == "core"}
    hub._uni = real_teams(e2e.build_universe(), cfg)
    hub.save()
    svc = rfakes.make_services(cfg, season=SeasonAdapter(cfg), store=EngineStore(cfg), writer=UniWriter(cfg),
                               exporter=SiteExporter(cfg))
    svc.game = ZenGMGame(cfg, hub=hub, runner=runner)
    svc.guard = None
    return cfg, hub, gateway, svc, clock


def run_seasons(runner, seasons=3):
    cfg, hub, gateway, svc, clock = setup(runner)
    start, levels = hub.uni["calendar"]["season"], []
    for _ in range(200):
        assert e2e.run_once(svc, hub, gateway, clock) == 0, e2e.LOG[-6:]
        f = e2e.friend(hub)
        if f["level"] not in levels:
            levels.append(f["level"])
        if hub.uni["calendar"]["phase"] == "offseason" and f["level"] != "pro":
            f["class_year"], f["age"] = 4, 17 if f["level"] == "prep" else 21
        if hub.uni["calendar"]["season"] >= start + seasons and hub.uni["calendar"]["phase"] == "preseason":
            break
    return cfg, hub, gateway, levels


def test_seasons_through_the_runner():
    cfg, hub, gateway, levels = run_seasons(zfakes.FakeRunner())
    assert levels == ["prep", "college", "pro"], levels
    f = e2e.friend(hub)
    assert f["career"]["games"] > 10 and f["career"]["pts"] > 0, "box lines found the friend by his seat id"
    pays = [k for (pid, k) in gateway.ledger if k.endswith(":sim_pay")]
    assert len(pays) == len(set(pays))
    for key in ("prep", "college", "pro"):
        world = wd.load(cfg.save_dir(key))
        assert world and world["champions"], f"{key} crowned a champion"
        assert (cfg.web_data_dir / "leagues" / key / "standings.json").exists()
    universe = json.loads((cfg.web_data_dir / "universe.json").read_text())
    assert [l["key"] for l in universe["leagues"]] == ["prep", "college", "pro"]
    records = json.loads((cfg.web_data_dir / "records.json").read_text())
    assert [b["key"] for b in records["leagues"]] == ["prep", "college", "pro"], "records split by league"
    careers = [r for b in records["leagues"] for r in b["career"][0]["rows"]]
    assert careers and any("-" in r["span"] for r in careers), "career totals span real seasons"
    page = json.loads(next((cfg.web_data_dir / "players").glob("p_*.json")).read_text())
    assert page["ratings_kind"] == "numbers" and page["game_log"]["rows"]
    events = {e["type"] for e in hub.events.read()}
    assert {"draft_pick", "signing", "award"} <= events, events


def test_real_runner_if_built():
    folder = os.environ.get("CV_SIM_DIR")
    if not folder or not (Path(folder) / "dist" / "run.mjs").exists():
        print("skip: CV_SIM_DIR has no built runner")
        return
    from cv.zengm.sim import NodeRunner
    cfg, hub, gateway, levels = run_seasons(NodeRunner(folder), seasons=1)
    world = wd.load(cfg.save_dir("pro"))
    games = [b for b in world["boxes"].values()]
    pts = [s["players"][0]["line"]["pts"] for b in games for s in b["teams"]]
    assert games and max(pts) > 0
    assert all(b.get("pog") for b in games) and any(p["line"]["grade"] for b in games for s in b["teams"] for p in s["players"])
    assert list((cfg.save_dir("pro") / "pbp").rglob("*.json.gz")), "play-by-play is kept for replays"
    assert all(t.get("style") for t in world["teams"]) and world["rivals"]
    assert any(a["award"] == "Slam Dunk Contest Winner" for a in world["season_awards"]), "all-star contests ran"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
