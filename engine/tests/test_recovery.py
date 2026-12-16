"""A run that crashes after every journaled step, restarts from disk and re-reads the (stale) database rows each
time must end in exactly the universe and outbound rows of a run that never crashed. Covers regular post-sim runs
and the offseason run (summer and the rest of the offseason steps)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
import test_e2e_fake_game as e2e  # noqa: E402
from cv.adapters import hub as hubmod  # noqa: E402
from cv.adapters.content import load_content  # noqa: E402
from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.adapters.store import EngineStore  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.season import journal as jr  # noqa: E402
from cv.store import JsonStore, MemoryGateway  # noqa: E402

LOG = []
QUIET = dict(sleep=lambda s: None, log=LOG.append)
REAL_RUN_STEP = jr.run_step
ARMED = {"on": False}


def crashing_run_step(holder, run_id, step, inputs, fn, save):
    fresh = not jr.is_done(holder.get("journal", {}), run_id, step)
    out = REAL_RUN_STEP(holder, run_id, step, inputs, fn, save)
    if fresh and ARMED["on"]:
        raise rfakes.Crash(f"{run_id}:{step}")
    return out


def world():
    cfg = rfakes.make_config(CV_REGULAR_DAYS="28", CV_PRESEASON_DAYS="28", CV_PUBLISH="0", CV_HTML_EXPORT="0")
    clock = {"now": datetime(2030, 10, 1, 19, 30, tzinfo=timezone.utc)}
    gateway = MemoryGateway([e2e.friend_row()])
    gateway.settings_data["fans_v2_enabled"] = True
    hub = hubmod.install_hub(cfg, hubmod.Hub(cfg, kv=JsonStore(cfg.data_dir / "store"), gateway=gateway,
                                             content=load_content(cfg.repo), feed=e2e.SyntheticFeed(),
                                             clock=lambda: clock["now"]))
    gateway.nodes[e2e.FRIEND_DB_ID] = {n["id"] for n in hub.content["raw_tree"]["nodes"]
                                       if n["level"] == "prep" and n["path"] == "core"}
    hub._uni = e2e.build_universe()
    hub.save()
    svc = rfakes.make_services(cfg, season=SeasonAdapter(cfg), store=EngineStore(cfg), writer=e2e.Writer(),
                               exporter=SiteExporter(cfg))
    return {"cfg": cfg, "clock": clock, "gateway": gateway, "hub": hub, "svc": svc}


def new_process(w):
    w["hub"]._uni = None
    w["hub"].pulled = False


def act(w):
    w["clock"]["now"] += timedelta(days=1)
    e2e.act_as_the_player(w["gateway"])
    new_process(w)


def run_clean(w):
    """One nightly run in its own process: the universe comes from disk."""
    act(w)
    assert daily.run_daily(w["svc"], force=True, **QUIET) == 0, LOG[-4:]


def run_crashing(w):
    """Every journaled step that finishes is followed by a crash; the restart reloads the universe from disk."""
    act(w)
    restarts = 0
    while True:
        ARMED["on"] = True
        try:
            code = daily.run_daily(w["svc"], force=True, **QUIET)
            break
        except rfakes.Crash:
            restarts += 1
            new_process(w)
        finally:
            ARMED["on"] = False
    assert code == 0, LOG[-4:]
    return restarts


def universe(w):
    uni = json.loads(json.dumps(w["hub"].uni, sort_keys=True))
    for run in uni.get("journal", {}).values():
        for rec in run.values():
            rec.pop("attempts", None)
    for deal in uni.get("deals", {}).values():  # a copy of the ledger entry; only uni["ledger"] marks what was sent
        for entry in deal.get("points_entries") or []:
            entry.pop("pushed", None)
    named = {d["id"]: d["key"] for d in getattr(w["gateway"], "brand_deals", {}).values()}
    for p in uni["players"].values():  # database ids follow insert order; what matters is each deal names its own row
        for d in (p.get("brand") or {}).get("deals", {}).values():
            if d.get("db_id") is not None:
                d["db_id"] = named[d["db_id"]]
    return uni


def outbound(w):
    gw = {k: v for k, v in vars(w["gateway"]).items() if not k.startswith("_")}
    gw["sims"] = {sid: {k: (v if k != "summary" else {a: b for a, b in v.items() if a != "run"}) for k, v in s.items()
                        if k not in ("started_at", "finished_at")} for sid, s in gw["sims"].items()}  # run ids differ
    gw["brand_deals"] = {d["key"]: {k: v for k, v in d.items() if k != "id"} for d in gw.get("brand_deals", {}).values()}
    gw["events"] = [{k: e[k] for k in ("id", "type", "payload")} for e in w["hub"].events.read()
                    if e["type"] not in ("run_repaired", "sim_started", "sim_finished")]
    plain = lambda v: {str(k): plain(x) for k, x in v.items()} if isinstance(v, dict) else \
        [plain(x) for x in v] if isinstance(v, (list, tuple)) else sorted(v) if isinstance(v, set) else v
    return json.loads(json.dumps(plain(gw), sort_keys=True, default=str))


def first_diff(a, b, path=""):
    if type(a) is not type(b):
        return f"{path}: {a!r:.120} != {b!r:.120}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}/{k}: only in {'crashed' if k in b else 'clean'}"
            found = first_diff(a[k], b[k], f"{path}/{k}")
            if found:
                return found
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: {len(a)} items != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            found = first_diff(x, y, f"{path}[{i}]")
            if found:
                return found
        return None
    return None if a == b else f"{path}: {a!r:.120} != {b!r:.120}"


def test_crash_after_every_step_matches_a_clean_run():
    clean, crashed = world(), world()
    jr.run_step = crashing_run_step
    kinds = []
    try:
        for _ in range(40):
            run_clean(clean)
            restarts = run_crashing(crashed)
            kinds.append(clean["hub"].uni["planned"]["kind"])
            assert restarts >= 3, f"each run is cut at every step ({restarts})"
            for label, a, b in (("universe", universe(clean), universe(crashed)),
                                ("outbound", outbound(clean), outbound(crashed))):
                diff = first_diff(a, b)
                assert diff is None, f"after run {len(kinds)} ({kinds[-1]}) the {label} differs at {diff}"
            friend = clean["hub"].uni["players"]["p_3f98e277"]
            if friend.get("summer") and kinds.count("regular") >= 2 and kinds[-1] == "regular":
                break
    finally:
        jr.run_step = REAL_RUN_STEP
    assert "offseason" in kinds and "regular" in kinds, kinds
    f = crashed["hub"].uni["players"]["p_3f98e277"]
    assert f.get("summer"), "the offseason played his summer"
    assert f["fans"] > 0 and crashed["gateway"].players[e2e.FRIEND_DB_ID]["fans"] == f["fans"]
    assert crashed["gateway"].balances[e2e.FRIEND_DB_ID] == f["points"] > 0


def game_rim(hub):
    """The rim tendency the real ZenGM roster input gives the friend right now."""
    from cv.zengm.game import ZenGMGame
    p = e2e.friend(hub)
    zg = ZenGMGame(hub.config, hub=hub, runner=object())
    team = zg.team_input({"teams": [{"id": p["team"], "style": {}}], "injuries": {}}, p["team"], [(p, 1)], False)
    return team["players"][0]["tend"].get("rim", 1.0)


def test_games_use_the_week_saved_for_that_sim():
    """Two opposite weeks in a row: each sim's games use the week saved for that sim, never the one before. A restart
    between league preparations reuses the inputs read at the claim, even if the database row changed since."""
    seen = {}
    for crash in (False, True):
        w = world()
        run_clean(w)
        g, svc = w["gateway"], w["svc"]
        calls, real_phase, real_pending = [], svc.game.run_phase, svc.store.pending_changes
        svc.game.run_phase = lambda *a, **kw: (calls.append(game_rim(w["hub"])), real_phase(*a, **kw))[1]
        for want in (1, -1):
            act(w)
            sid = next(i for i, s in sorted(g.sims.items()) if s["status"] == "scheduled")
            g.weeks[e2e.FRIEND_DB_ID, sid]["sliders"] = {"threes": 1, "attack_rim": want}
            calls.clear()
            asked = []

            def pending(league):
                asked.append(league)
                if crash and len(asked) == 2:  # the first league is prepared; the process dies before the next
                    g.weeks[e2e.FRIEND_DB_ID, sid]["sliders"] = {"threes": 1, "attack_rim": -want}
                    raise rfakes.Crash("between league preparations")
                return real_pending(league)
            svc.store.pending_changes = pending
            try:
                code = daily.run_daily(svc, force=True, **QUIET)
            except rfakes.Crash:
                new_process(w)
                code = daily.run_daily(svc, force=True, **QUIET)
            svc.store.pending_changes = real_pending
            assert code == 0, LOG[-4:]
            assert len(asked) == (4 if crash else 3), f"the restart came between preparations: {asked}"
            assert len(calls) == 3 and len(set(calls)) == 1, f"every league plays with one input: {calls}"
            assert (calls[0] > 1) if want > 0 else (calls[0] < 1), f"week attack_rim {want} played as rim {calls[0]}"
            seen.setdefault(want, set()).add(calls[0])
    assert all(len(v) == 1 for v in seen.values()), f"a restart changed the game input: {seen}"


if __name__ == "__main__":
    test_games_use_the_week_saved_for_that_sim()
    test_crash_after_every_step_matches_a_clean_run()
    print("ok test_recovery")
