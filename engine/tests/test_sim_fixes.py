"""Prep overtime, seats that never run out, new friends near home with a starting boost, a 12-sim regular season
and a regular-season audit."""
import copy
import os
import random
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.adapters import friends as fr  # noqa: E402
from cv.season import calendar as cal  # noqa: E402
from cv.season.generate import new_player, overall  # noqa: E402
from cv.season.util import rng_for  # noqa: E402
from cv.season.audit import stat_audit  # noqa: E402
from cv.zengm import world as wd  # noqa: E402
from cv.zengm.game import SEATS, ZenGMGame, ensure_seats  # noqa: E402

PREP_TEAMS = ["ALB", "ARI", "BOS", "CAR", "DAL", "ELM", "FLE", "GAR", "HOU", "IND", "JAX", "KEN", "LIM", "MOB", "NEW", "OAK"]
LEAGUES = (("prep", 14, 172), ("college", 14, 172), ("pro", 14, 172))


class FakeHub:
    def __init__(self, friends=4, teams=PREP_TEAMS):
        self.config = SimpleNamespace(engine="zengm", repo=Path(__file__).resolve().parents[2])
        self.seed = "cv"
        self.uni = {"db": {}, "deals": {}, "offers": {}, "contract_offers": {}, "planned": {"key": "s1"},
                    "teams": {t: {"id": t, "name": t, "league": "prep"} for t in teams},
                    "slots": {"prep": {t: [] for t in teams}},
                    "players": {f"p_{n:04x}": {"id": f"p_{n:04x}", "name": f"Friend {n}", "friend": True, "status": "pending"}
                                for n in range(friends)}}
        self.gateway = SimpleNamespace(live_players=lambda: [], week=lambda _id: {})
        self.events = SimpleNamespace(emit=lambda *a, **k: self.alerts.append(a))
        self.alerts = []

    def save(self):
        pass


def placed(hub):
    return {pid: p["team"] for pid, p in hub.uni["players"].items() if p["status"] == "active"}


def test_new_friends_go_to_a_random_team_the_same_every_run():
    hub = FakeHub(friends=4)
    again = copy.deepcopy(hub)
    fr.pull_friends(hub)
    fr.pull_friends(again)
    teams = placed(hub)
    assert len(teams) == 4 and not hub.alerts
    assert teams == placed(again), "a re-run seats everyone on the same team"
    assert sorted(teams.values()) != PREP_TEAMS[:4], "not the alphabetically first teams any more"
    for pid, tid in teams.items():
        assert tid == fr.random_team([{"id": t} for t in PREP_TEAMS], {"id": pid}, "cv")
        assert hub.uni["players"][pid]["slot"]["team"] == tid
    spread = {fr.random_team([{"id": t} for t in PREP_TEAMS], {"id": f"p_{n}"}) for n in range(200)}
    assert spread == set(PREP_TEAMS)


def test_existing_friends_stay_and_the_picker_can_be_replaced():
    hub = FakeHub(friends=2)
    fr.pull_friends(hub)
    before = placed(hub)
    hub.uni["players"]["p_new"] = {"id": "p_new", "name": "New", "friend": True, "status": "pending"}
    seen = []

    def nearest(teams, friend):
        seen.append(([t["id"] for t in teams], friend["id"]))
        return "OAK"

    assert fr.place_new_friends(hub.uni, picker=nearest) == []
    after = placed(hub)
    assert {k: after[k] for k in before} == before, "friends already seated do not move"
    assert after["p_new"] == "OAK" and seen == [(PREP_TEAMS, "p_new")], seen


def test_a_new_friend_always_finds_a_seat():
    hub = FakeHub(friends=3 * SEATS, teams=["ALB", "ARI"])
    fr.pull_friends(hub)
    assert not hub.alerts and len(placed(hub)) == 3 * SEATS, hub.alerts
    fr.pull_friends(hub)
    for team in hub.uni["slots"]["prep"].values():
        assert sum(not s["claimed_by"] for s in team) == SEATS, "every roster keeps open seats"
    fids = [s["fid"] for team in hub.uni["slots"]["prep"].values() for s in team]
    assert len(fids) == len(set(fids))
    claimed = {s["fid"]: s["claimed_by"] for team in hub.uni["slots"]["prep"].values() for s in team if s["claimed_by"]}
    ensure_seats(hub, "prep")
    assert claimed == {s["fid"]: s["claimed_by"] for team in hub.uni["slots"]["prep"].values() for s in team
                       if s["claimed_by"]}, "topping up never touches a claimed seat"


def run_regular(state, cfg):
    sims = []
    while not cal.phase_complete(state, cfg):
        plan = cal.plan_sim(state, cfg)
        sims.append((plan.sim_id, {k: (l["start"], l["days"]) for k, l in plan.legs.items()}, plan.completes_phase))
        state = cal.apply_sim(state, plan)
    return sims, state


def test_regular_season_is_twelve_sims_from_the_start():
    cfg = cal.CalendarConfig(leagues=LEAGUES)
    state = cal.CalendarState(season=2026, phase="regular", leagues={k: {"phase": "regular", "day": 0} for k, _, _ in LEAGUES})
    sims, state = run_regular(state, cfg)
    assert [s[0] for s in sims] == [f"s2026-regular-{n}" for n in range(1, 13)]
    assert [s[1]["prep"][1] for s in sims] == [14] * 11 + [18]
    assert [s[2] for s in sims] == [False] * 11 + [True]
    state = cal.advance_phase(state, cfg)
    assert cal.plan_sim(state, cfg).sim_id == "s2026-playoffs-1"


def test_season_in_progress_after_regular_sim_5():
    """Live: preseason and regular sims 1 to 5 are done (league day 70 of 172). Sims 6 to 11 stay 14 days, sim 12
    runs days 154 to 172 (game days 169 to 186, so the last prep/college games on 181 and pro on 183 are in it)."""
    cfg = cal.CalendarConfig(leagues=LEAGUES)
    live = cal.CalendarState(season=2026, phase="regular", day_in_phase=70, sims_in_phase=5, sims_in_season=5,
                             leagues={k: {"phase": "regular", "day": 70} for k, _, _ in LEAGUES})
    sims, state = run_regular(live, cfg)
    assert [s[0] for s in sims] == [f"s2026-regular-{n}" for n in range(6, 13)]
    assert [s[1]["prep"] for s in sims] == [(70 + 14 * n, 14) for n in range(6)] + [(154, 18)]
    first_regular = 15
    last = sims[-1][1]["pro"]
    assert first_regular + last[0] <= 183 <= first_regular + last[0] + last[1] - 1 and first_regular + 172 - 1 == 186
    assert state.sims_in_season == 12
    assert cal.plan_sim(cal.advance_phase(state, cfg), cfg).sim_id == "s2026-playoffs-1"


def test_audit_counts_regular_season_games_only():
    teams = [{"id": f"T{i}", "name": f"T{i}"} for i in range(4)]
    w = wd.new_season("prep", 2026, teams, {"preseason": 14, "regular": 60})
    for g in w["schedule"]:
        if g["phase"] == "preseason":
            w["results"][str(g["gid"])] = {"home": 60, "away": 55, "ot": 0}
    regular = [g for g in w["schedule"] if g["phase"] == "regular"][:2]
    for g in regular:
        w["results"][str(g["gid"])] = {"home": 60, "away": 55, "ot": 0}
    w["stats"] = {"1": {"gp": 2, "pts": 40, "reb": 20, "ast": 10, "fgm": 16, "fga": 36}}
    assert stat_audit(w, min_games=1) == [], stat_audit(w, min_games=1)
    w["results"] = {str(g["gid"]): {"home": 60, "away": 55, "ot": 0} for g in w["schedule"] if g["phase"] == "regular"}
    assert stat_audit(w, min_games=5) == [], "no player has 5 games yet: no '0.0 leader' alarm"
    w["stats"]["1"].update(gp=5, pts=500, reb=50, ast=25)
    assert stat_audit(w, min_games=5) == ["prep pts leader averages 100.0, outside 14 to 36"]


def test_prep_rules_leave_overtime_on():
    zengm = wd.rules_for("prep")["zengm"]
    assert zengm.get("numPeriods", 4) * zengm["quarterLength"] == 32
    assert not {"maxOvertimes", "maxOvertimesPlayoffs", "shootoutRounds", "elam"} & set(zengm)


def test_prep_games_reach_overtime_through_the_real_runner():
    folder = os.environ.get("CV_SIM_DIR")
    if not folder or not (Path(folder) / "dist" / "run.mjs").exists():
        print("skip: CV_SIM_DIR has no built runner")
        return
    from cv.zengm.sim import NodeRunner
    rng = random.Random(1)
    keys = ("hgt", "stre", "spd", "jmp", "endu", "ins", "dnk", "ft", "fg", "tp", "oiq", "diq", "drb", "pss", "reb")

    def team(tid):
        return {"id": tid, "players": [{"id": 100 * len(tid) + k, "name": f"{tid}{k}", "ratings": {r: rng.randint(30, 55) for r in keys},
                                        "pt": 0.75 if k >= 10 else 1} for k in range(13)]}

    teams = [{"id": "T0", "name": "T0"}, {"id": "T1", "name": "T1"}]
    world = wd.new_season("prep", 2026, teams, {"preseason": 14, "regular": 60})
    home, away = team("T0"), team("T1")
    games = [{"gid": n, "day": 15, "seed": f"2026:prep:{n}", "home": home, "away": away} for n in range(1, 301)]
    out = NodeRunner(folder)({"rules": world["rules"]["zengm"], "playoffs": False, "season": 2026, "games": games})
    ot = [r for r in out if r["overtimes"]]
    assert len(ot) >= 3, f"prep went to overtime {len(ot)} times in 300 games"
    assert all(len(r["teams"][0]["qtrs"]) == 4 + r["overtimes"] for r in out)
    game = ZenGMGame.__new__(ZenGMGame)
    g = {"gid": ot[0]["gid"], "day": 15, "home": "T0", "away": "T1", "phase": "regular"}
    world.update(injuries={}, highlights=[])
    game.file_game(world, g, ot[0])
    assert world["results"][str(g["gid"])]["ot"] == ot[0]["overtimes"] >= 1

REAL_PREP = ["SAS", "WET", "PIE", "LIN", "MTL", "ALB", "QUA", "REN", "LOU", "MEM", "LIT", "JAC", "DAL", "JER", "ARI", "FLE"]


def test_new_friend_goes_to_the_nearest_open_team():
    teams = [{"id": t} for t in REAL_PREP]
    near = lambda home, pool=teams, pid="p_x": fr.nearest_team(pool, {"id": pid, "hometown": home})
    assert near("CO") == "FLE" and near("TX") == "DAL" and near("ny") == "ALB" and near("KY") == "LOU"
    assert near("MA") == "QUA" and near("NE") in ("FLE", "LIN") and near("ND") == "PIE" and near("WA") == "WET"
    assert near("CO", [t for t in teams if t["id"] != "FLE"]) == "PIE", "full teams are not candidates"
    for home in (None, "", "XX", "Denver"):
        assert near(home) == fr.random_team(teams, {"id": "p_x"}), "no usable hometown: the seeded random team"
    twins = [{"id": "AAA"}, {"id": "BBB"}]
    fr.CITIES.update(AAA=(40.0, -100.0), BBB=(40.0, -100.0))
    try:
        picks = {fr.nearest_team(twins, {"id": f"p_{n}", "hometown": "KS"}) for n in range(40)}
        assert picks == {"AAA", "BBB"}, "a tie is broken at random"
        assert fr.nearest_team(twins, {"id": "p_1", "hometown": "KS"}) == fr.nearest_team(twins, {"id": "p_1", "hometown": "KS"})
    finally:
        del fr.CITIES["AAA"], fr.CITIES["BBB"]
    hub = FakeHub(friends=0, teams=REAL_PREP)
    hub.uni["players"]["p_co"] = {"id": "p_co", "name": "Colo", "friend": True, "status": "pending", "hometown": "CO"}
    fr.pull_friends(hub)
    assert placed(hub) == {"p_co": "FLE"}


def boost_uni(friend_ratings):
    rng = rng_for("test", "boost")
    hub = FakeHub(friends=0, teams=REAL_PREP)
    for n in range(60):
        p = new_player(rng, "prep", 14 + n % 4, 1 + n % 4)
        p["team"] = REAL_PREP[n % 16]
        hub.uni["players"][p["id"]] = p
    friend = {"id": "p_new", "name": "New", "friend": True, "status": "pending", "level": "prep", "age": 14,
              "height": 72, "ratings": dict(friend_ratings),
              "potentials": {"Pot3pShot": friend_ratings["3pShot"] + 10, "PotBlocking": friend_ratings["Blocking"] + 5}}
    hub.uni["players"]["p_new"] = friend
    return hub, friend


SHOOTER = {"InsideScoring": 26, "JumpShot": 40, "FtShot": 38, "3pShot": 42, "Handling": 34, "Passing": 30,
           "Quickness": 33, "PostDefense": 22, "PerimeterDefense": 30, "Stealing": 28, "Blocking": 18, "OReb": 20,
           "DReb": 24, "Jumping": 30, "Strength": 24, "Stamina": 35}


def test_new_friend_starts_at_the_average_for_his_age():
    hub, friend = boost_uni(SHOOTER)
    avg = fr.age_average(hub.uni, "prep", 14)
    start = overall(friend)
    assert avg - start > 1
    fr.pull_friends(hub)
    assert friend["team"] and friend["start_boost_applied"]
    assert abs(overall(friend) - avg) <= 0.1, (overall(friend), avg)
    assert friend["start_boost"] == {"overall": round(overall(friend) - start, 1), "reason": fr.BOOST_REASON}
    gains = {k: friend["ratings"][k] - v for k, v in SHOOTER.items()}
    assert all(g >= 0 for g in gains.values()) and gains["3pShot"] >= gains["Blocking"], "his build keeps its shape"
    assert friend["height"] == 72
    assert friend["potentials"]["Pot3pShot"] == friend["ratings"]["3pShot"] + 10
    assert friend["potentials"]["PotBlocking"] == friend["ratings"]["Blocking"] + 5
    after = dict(friend["ratings"])
    fr.pull_friends(hub)
    assert friend["ratings"] == after, "once only"


def test_friends_seated_before_the_boost_get_it_once():
    hub, friend = boost_uni(SHOOTER)
    friend.update(status="active", team="FLE", slot={"league": "prep", "team": "FLE"})
    strong = dict(friend, id="p_strong", ratings={k: 60 for k in SHOOTER}, potentials={})
    hub.uni["players"]["p_strong"] = strong
    done = fr.repair_start_boosts(hub.uni)
    assert done["p_new"]["overall"] > 1 and done["p_strong"] is None
    assert friend["team"] == "FLE" and strong["start_boost_applied"] and "start_boost" not in strong
    assert fr.repair_start_boosts(hub.uni) == {}
    once = dict(friend["ratings"])
    fr.pull_friends(hub)
    assert friend["ratings"] == once and placed(hub)["p_new"] == "FLE"


def test_workload_is_seeded_once_from_the_box_scores_already_read():
    import tempfile
    teams = [{"id": t, "name": t} for t in ("FLE", "DAL", "ALB", "ARI")]
    w = wd.new_season("prep", 2026, teams, {"preseason": 14, "regular": 60})
    line = lambda mins, gs: {"min": mins, "gs": gs, "pts": 2}
    box = lambda tid, sid, mins, gs: {"teams": [{"tid": tid, "qtrs": [], "players": [{"sid": sid, "line": line(mins, gs)}]}]}
    pre = next(g for g in w["schedule"] if g["phase"] == "preseason" and "FLE" in (g["home"], g["away"]))
    fle = [g for g in w["schedule"] if g["phase"] == "regular" and "FLE" in (g["home"], g["away"])]
    w["boxes"] = {str(pre["gid"]): box("FLE", 50204, 20, 1), str(fle[0]["gid"]): box("FLE", 50204, 25, 1),
                  str(fle[1]["gid"]): box("FLE", 50204, 12, 0), str(fle[2]["gid"]): box("FLE", 50204, 0, 0),
                  str(fle[3]["gid"]): box("DAL", 50204, 30, 1), str(fle[-1]["gid"]): box("FLE", 50204, 30, 1)}
    upto = fle[3]["day"]
    with tempfile.TemporaryDirectory() as tmp:
        wd.save(Path(tmp) / "prep", w)
        friend = {"id": "p_tg", "friend": True, "status": "active", "team": "FLE", "save": {"league": "prep", "fid": 50204}}
        done = {"id": "p_done", "friend": True, "status": "active", "team": "FLE", "workload": {"2026": {"gp": 1, "gs": 1}},
                "save": {"league": "prep", "fid": 50204}}
        uni = {"calendar": {"season": 2026}, "last_day": {"prep": upto}, "last_day_season": {"prep": 2026},
               "players": {"p_tg": friend, "p_done": done}}
        hub = SimpleNamespace(uni=uni, config=SimpleNamespace(save_dir=lambda key: Path(tmp) / key))
        assert fr.seed_workload(hub) == {"p_tg": {"gp": 2, "gs": 1}}, "regular season, played, his team, already read"
        assert done["workload"]["2026"] == {"gp": 1, "gs": 1} and fr.seed_workload(hub) == {}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
