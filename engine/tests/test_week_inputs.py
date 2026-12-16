"""Review 3, finding 1: every game of a sim is played with the week saved for that sim. The team payload handed to
ZenGM must carry this week's three and foul tendencies (not last week's, which settlement only refreshes after the
games), a range unlocked this week (+2), and the same inputs after a restart in the middle of the sim."""
import copy
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rfakes  # noqa: E402
import test_e2e_fake_game as e2e  # noqa: E402
import test_zengm as z  # noqa: E402
import zfakes  # noqa: E402
from cv.adapters import hub as hubmod  # noqa: E402
from cv.adapters.content import load_content  # noqa: E402
from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.adapters.store import EngineStore  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.store import JsonStore, MemoryGateway, rows  # noqa: E402
from cv.zengm.game import ZenGMGame  # noqa: E402
from cv.zengm.mapping import sim_tendencies  # noqa: E402
from cv.zengm.writer import UniWriter  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SPEC = {s["id"]: s for s in json.loads((ROOT / "game" / "sliders.json").read_text(encoding="utf-8"))["sliders"]}
DB = e2e.FRIEND_DB_ID


def by_hand(base, sliders):
    """3pUsage and Fouling straight from game/sliders.json: the base plus each slider's side times its steps."""
    out = dict(base)
    for style, step in sliders.items():
        side = SPEC[style]["plus" if step > 0 else "minus"]
        for name, per in side.get("tendencies", {}).items():
            out[name] = out.get(name, 50) + per * abs(step)
    return {k: int(max(0, min(100, round(v)))) for k, v in out.items()}


class Spy:
    """Hands every payload to the real runner and keeps the friend's inputs exactly as ZenGM got them."""

    def __init__(self, runner, hub, game):
        self.runner, self.hub, self.game, self.seen = runner, hub, game, []
        if hasattr(runner, "contests"):
            self.contests = runner.contests

    def __call__(self, payload):
        p = e2e.friend(self.hub)
        for g in payload["games"]:
            for side in ("home", "away"):
                for sp in g[side]["players"]:
                    if sp["name"] == p["name"]:
                        self.seen.append({"tid": g[side]["id"], "sid": sp["id"], "tend": dict(sp["tend"]),
                                          "world": self.game.world, "player": copy.deepcopy(p)})
        return self.runner(payload)


def setup():
    folder = os.environ.get("CV_SIM_DIR")
    if folder and (Path(folder) / "dist" / "run.mjs").exists():
        from cv.zengm.sim import NodeRunner
        runner = NodeRunner(folder)
    else:
        print("note: CV_SIM_DIR has no built runner, using the fake one")
        runner = zfakes.FakeRunner()
    cfg = rfakes.make_config(**{"CV_ENGINE": "zengm", "CV_REGULAR_DAYS": "42", "CV_PRESEASON_DAYS": "14",
                                "CV_PLAYOFF_DAYS": "14", "CV_PUBLISH": "0"})
    hubmod.reset_hubs()
    clock = {"now": e2e.datetime(2030, 10, 1, 19, 30, tzinfo=e2e.timezone.utc)}
    gateway = MemoryGateway([e2e.friend_row()])
    hub = hubmod.install_hub(cfg, hubmod.Hub(cfg, kv=JsonStore(cfg.data_dir / "store"), gateway=gateway,
                                             content=load_content(cfg.repo), clock=lambda: clock["now"]))
    gateway.nodes[DB] = {n["id"] for n in hub.content["raw_tree"]["nodes"] if n["level"] == "prep" and n["path"] == "core"}
    hub._uni = z.real_teams(e2e.build_universe(), cfg)
    hub.save()
    svc = rfakes.make_services(cfg, season=SeasonAdapter(cfg), store=EngineStore(cfg), writer=UniWriter(cfg),
                               exporter=SiteExporter(cfg))
    svc.game = ZenGMGame(cfg, hub=hub, runner=runner)
    svc.game.runner = Spy(runner, hub, svc.game)
    svc.guard = None
    return hub, gateway, svc, clock


def new_process(hub, svc):
    hub._uni = None
    hub.pulled = False
    svc.game.close()


# The prep core nodes the friend owns open gamble_defense and physical both ways. A slasher pick bought this week
# opens attack_rim to +2: the database counts it at once, the engine only applies the node after the games.
RANGES = {s: {"lo": -1, "hi": 1} for s in SPEC}
RANGES.update(gamble_defense={"lo": -2, "hi": 2}, physical={"lo": -2, "hi": 2}, attack_rim={"lo": -1, "hi": 2})
UP = {"threes": 1, "attack_rim": 2, "post_up": 1, "pass_first": 1, "crash_boards": 1, "gamble_defense": 2, "physical": 2}
DOWN = {"threes": -1, "attack_rim": -1, "post_up": -1, "pass_first": -1, "crash_boards": -1, "gamble_defense": -2,
        "physical": -2}


def expected_tend(svc, seen, week):
    """The same mapping and team style, on a copy holding this week's sliders and hand-made tendencies."""
    alt = copy.deepcopy(seen["player"])
    alt.update(sliders=dict(week), slider_ranges=copy.deepcopy(RANGES),
               tendencies=by_hand(alt["base_tendencies"], week))
    team = ZenGMGame.team_input(svc.game, seen["world"], seen["tid"], [(alt, seen["sid"])], False)
    return team["players"][0]["tend"], alt["tendencies"]


def play_week(hub, gateway, svc, clock, week, crash_with=None):
    clock["now"] += e2e.timedelta(days=1)
    e2e.act_as_the_player(gateway)
    sid = next(i for i, s in sorted(gateway.sims.items()) if s["status"] == "scheduled")
    gateway.weeks[DB, sid]["sliders"] = dict(week)
    new_process(hub, svc)
    svc.game.runner.seen.clear()
    real_pending, asked = svc.store.pending_changes, []

    def pending(league):
        asked.append(league)
        if crash_with and len(asked) == 2:  # one league is prepared, the row changes, the process dies
            gateway.weeks[DB, sid]["sliders"] = dict(crash_with)
            raise rfakes.Crash("between league preparations")
        return real_pending(league)
    svc.store.pending_changes = pending
    try:
        code = daily.run_daily(svc, force=True, **e2e.QUIET)
    except rfakes.Crash:
        new_process(hub, svc)
        code = daily.run_daily(svc, force=True, **e2e.QUIET)
    svc.store.pending_changes = real_pending
    assert code == 0, e2e.LOG[-6:]
    assert len(asked) == (4 if crash_with else 3), f"the restart came between preparations: {asked}"
    return list(svc.game.runner.seen)


def test_every_slider_plays_this_weeks_value_in_the_zengm_payload():
    hub, gateway, svc, clock = setup()
    assert e2e.run_once(svc, hub, gateway, clock) == 0, e2e.LOG[-6:]
    gateway.nodes[DB].add("pick.slasher")
    gateway.players[DB]["slider_ranges"] = copy.deepcopy(RANGES)
    played = {}
    for name, week, crash in (("up", UP, None), ("down", DOWN, UP), ("up again", UP, None)):
        seen = play_week(hub, gateway, svc, clock, week, crash)
        assert seen, f"{name}: the friend played no game"
        for s in seen:
            want, hand = expected_tend(svc, s, week)
            assert s["tend"] == want, f"{name}: ZenGM got {s['tend']}, this week is {want} (tendencies {hand})"
            assert s["player"]["tendencies"] == hand, f"{name}: played with {s['player']['tendencies']}, not {hand}"
        played[name] = seen[0]["tend"]
        assert e2e.friend(hub)["tendencies"] == by_hand(e2e.friend(hub)["base_tendencies"], week), "settled the same"
    assert played["up"]["three"] != played["down"]["three"] and played["up"]["foul"] > played["down"]["foul"]
    assert played["up"]["rim"] > played["down"]["rim"]


def test_a_range_unlocked_this_week_plays_at_its_new_edge():
    p = {"sliders": {}, "morale": 50, "last_focus": "shooting", "slider_ranges": {"gamble_defense": {"lo": -2, "hi": 2}}}
    row = {"slider_ranges": {"attack_rim": {"lo": -1, "hi": 2}, "gamble_defense": {"lo": -2, "hi": 2}}}
    rows.sync_from_row(p, row, {"sliders": {"attack_rim": 2, "gamble_defense": -2}})
    assert p["sliders"] == {"attack_rim": 2, "gamble_defense": -2}
    assert sim_tendencies(p)["rim"] == 1.6, f"a +2 rim plays as {sim_tendencies(p)['rim']}"


def test_the_row_range_wins_after_a_respec_and_a_missing_one_keeps_the_engines():
    p = {"sliders": {}, "morale": 50, "last_focus": "shooting", "slider_ranges": {"attack_rim": {"lo": -1, "hi": 2}}}
    rows.sync_from_row(p, {"slider_ranges": {"attack_rim": {"lo": -1, "hi": 1}}}, {"sliders": {"attack_rim": 2}})
    assert p["sliders"] == {"attack_rim": 1} and sim_tendencies(p)["rim"] == 1.3
    p = {"sliders": {}, "morale": 50, "last_focus": "shooting", "slider_ranges": {"attack_rim": {"lo": -1, "hi": 2}}}
    rows.sync_from_row(p, {}, {"sliders": {"attack_rim": 2}})
    assert sim_tendencies(p)["rim"] == 1.6, "an old row without ranges keeps what the engine already knows"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
