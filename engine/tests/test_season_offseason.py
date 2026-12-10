import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import calendar as cal
from cv.season import progression as prog
from cv.season.generate import new_player
from cv.season.seats import SeatError, Seats
from cv.season.util import clone, rng_for

CFG = prog.ProgressionConfig(seed="t")
LEAGUE_SHAPE = {"prep": (14, 4), "college": (18, 4), "pro": (21, 12)}
TEAMS = 4
PFX = {"prep": "pr", "college": "co", "pro": "pn"}


def build_universe():
    rng = rng_for("build")
    uni = {"calendar": cal.CalendarState(season=1, phase="offseason").to_dict(), "teams": {}, "players": {}}
    for league, (age0, _) in LEAGUE_SHAPE.items():
        for t in range(TEAMS):
            tid = f"{PFX[league]}{t}"
            uni["teams"][tid] = {"id": tid, "league": league, "prestige": 40 + 8 * t, "wins": 0, "losses": 0}
            for slot in range(12):
                if league == "pro":
                    p = new_player(rng, league, rng.randint(21, 33), slot + 1)
                else:
                    p = new_player(rng, league, age0 + slot % 4, slot % 4 + 1)
                p["team"] = tid
                uni["players"][p["id"]] = p
    friends = [("p", "p0", 4), ("p", "p1", 2), ("c", "c0", 4), ("c", "c1", 2), ("o", "o0", 3), ("o", "o1", 1)]
    plan = {}
    for i, (_, tid_prefix, year) in enumerate(friends):
        league = {"p": "prep", "c": "college", "o": "pro"}[friends[i][0]]
        tid = f"{PFX[league]}{tid_prefix[1:]}"
        age = LEAGUE_SHAPE[league][0] + (year - 1 if league != "pro" else 5)
        friend = new_player(rng, league, age, year)
        friend.update(friend=True, team=tid, id=f"p_friend{i}", name=f"Friend {i}")
        victim = next(p for p in uni["players"].values() if p["team"] == tid and not p["friend"])
        del uni["players"][victim["id"]]
        uni["players"][friend["id"]] = friend
        plan[friend["id"]] = (league, year)
    return uni, plan


def play_season(uni):
    rng = rng_for("games", uni["calendar"]["season"])
    for team in uni["teams"].values():
        team["wins"] = rng.randint(0, 20)
        team["losses"] = 20 - team["wins"]


def next_season(uni):
    state = cal.CalendarState.from_dict(uni["calendar"])
    cfg = cal.CalendarConfig()
    state = cal.apply_sim(state, cal.plan_sim(state, cfg))
    state = cal.advance_phase(state, cfg)
    uni["calendar"] = cal.CalendarState(state.season, "offseason").to_dict()


def expected_level(start_level, year, offseasons_done):
    level, y = start_level, year
    for _ in range(offseasons_done):
        if level == "pro":
            break
        if y >= 4:
            level, y = {"prep": "college", "college": "pro"}[level], 1
        else:
            y += 1
    return level


def check_universe(uni, plan, season):
    seats = Seats(uni, CFG)
    for tid, roster in seats.rosters.items():
        assert CFG.roster_cap - len(roster) >= CFG.spare_target, (season, tid, len(roster))
        assert len(roster) >= 1
    for pid, (level, year) in plan.items():
        p = uni["players"][pid]
        assert p["status"] == "active" and uni["teams"][p["team"]]["league"] == p["level"], (season, pid)
        assert p["level"] == expected_level(level, year, season), (season, pid, p["level"], p["class_year"])


def run_all(uni, seasons, crash_at=None):
    disk = {"state": clone(uni)}
    counter = {"n": 0}

    def save(state):
        counter["n"] += 1
        if crash_at is not None and counter["n"] == crash_at:
            raise KeyboardInterrupt("simulated crash")
        disk["state"] = json.loads(json.dumps(state))

    return disk, save


def test_five_seasons():
    uni, plan = build_universe()
    uni["declares"] = []
    for season in range(1, 6):
        play_season(uni)
        for pid, offer in list(uni.get("offers", {}).items()):
            offer["pick"] = offer["options"][-1]["team"]
        if season == 2:
            uni["declares"] = ["p_friend3"]
        prog.prepare_offers(uni, CFG, lambda s: None)
        for pid, offer in uni["offers"].items():
            offer["pick"] = offer["options"][-1]["team"] if season % 2 else None
            assert len(offer["options"]) == 3
        result = prog.run_offseason(uni, CFG, lambda s: None)
        assert result["ok"]
        assert prog.run_offseason(uni, CFG, lambda s: None)["skipped"]
        if season == 2:
            assert uni["players"]["p_friend3"]["level"] == "pro"
            assert uni["players"]["p_friend3"]["history"][-1]["to"] == "pro"
            plan.pop("p_friend3")
        check_universe(uni, plan, season)
        for level in ("prep", "college", "pro"):
            counts = [len([p for p in uni["players"].values() if p["team"] == f"{PFX[level]}{t}"]) for t in range(TEAMS)]
            assert min(counts) >= CFG.min_roster and max(counts) <= 12, (season, level, counts)
        assert len(uni["draft"][str(season)]) > 0
        next_season(uni)


def test_signing_names_the_prep_team_he_leaves():
    from cv.adapters import phases as adapter_phases

    class Hub:
        def save(self, state=None):
            pass

    uni, _ = build_universe()
    uni["declares"] = []
    for team in uni["teams"].values():
        team["name"] = f"Team {team['id']}"
    play_season(uni)
    prog.prepare_offers(uni, CFG, lambda s: None)
    leaving = {p["id"]: p["team"] for p in uni["players"].values() if p["level"] == "prep" and p["class_year"] == 4}
    assert adapter_phases.run_offseason(uni, CFG, Hub())["ok"]
    signings = [e["payload"] for e in uni["events"] if e["type"] == "signing"]
    assert signings and any(s["player_id"] == "p_friend0" for s in signings)
    for s in signings:
        moved = uni["players"][s["player_id"]]
        assert s["school"] == s["team"]["name"] == f"Team {moved['team']}" and moved["level"] == "college"
        assert s["from_team"] == f"Team {leaving[s['player_id']]}" and s["from_team"] != s["school"]


def test_resume_equals_uninterrupted():
    base, plan = build_universe()
    straight = clone(base)
    for _ in range(2):
        play_season(straight)
        prog.run_offseason(straight, CFG, lambda s: None)
        next_season(straight)

    for crash_at in (1, 3, 5, 7, 10):
        uni = clone(base)
        play_season(uni)
        disk, save = run_all(uni, 1, crash_at)
        try:
            prog.run_offseason(uni, CFG, save)
            raise AssertionError("expected crash")
        except KeyboardInterrupt:
            pass
        uni = json.loads(json.dumps(disk["state"]))
        first_open = next((n for n in prog.STEP_NAMES
                           if uni.get("journal", {}).get("offseason:1", {}).get(n, {}).get("status") != "done"), None)
        assert first_open == prog.STEP_NAMES[crash_at - 1], (crash_at, first_open)
        prog.run_offseason(uni, CFG, lambda s: None)
        next_season(uni)
        play_season(uni)
        prog.run_offseason(uni, CFG, lambda s: None)
        next_season(uni)
        a = {k: v for k, v in uni.items() if k != "journal"}
        b = {k: v for k, v in straight.items() if k != "journal"}
        assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True), crash_at


def test_failed_step_does_not_reapply():
    uni, plan = build_universe()
    play_season(uni)
    original = prog.STEPS
    calls = {"n": 0}

    def flaky(work, cfg):
        calls["n"] += 1
        if calls["n"] == 1:
            work["players"].clear()
            raise RuntimeError("fbpb3 hiccup")
        return prog.step_growth(work, cfg)

    prog.STEPS = tuple((n, flaky if n == "growth" else f) for n, f in original)
    try:
        try:
            prog.run_offseason(uni, CFG, lambda s: None)
            raise AssertionError
        except RuntimeError:
            pass
        assert uni["players"] and uni["journal"]["offseason:1"]["growth"]["status"] == "failed"
        ratings_before = {pid: dict(p["ratings"]) for pid, p in uni["players"].items()}
        assert prog.run_offseason(uni, CFG, lambda s: None)["ok"]
        assert uni["journal"]["offseason:1"]["growth"]["attempts"] == 2
    finally:
        prog.STEPS = original


def test_unplaced_friend_is_loud():
    uni, plan = build_universe()
    friend = uni["players"]["p_friend2"]
    friend["status"] = "fa"
    friend["team"] = None
    try:
        prog.verify(uni, CFG)
        raise AssertionError("should have raised")
    except prog.OffseasonError as exc:
        assert "p_friend2" in str(exc)
    uni, plan = build_universe()
    uni["calendar"]["phase"] = "regular"
    try:
        prog.run_offseason(uni, CFG, lambda s: None)
        raise AssertionError
    except prog.OffseasonError:
        pass


def test_full_pro_team_makes_room_for_drafted_friend():
    uni, plan = build_universe()
    for tid in ("pn0", "pn1", "pn2", "pn3"):
        for _ in range(3):
            filler = new_player(rng_for("fill", tid, _), "pro", 25, 3)
            filler["team"] = tid
            uni["players"][filler["id"]] = filler
    play_season(uni)
    prog.prepare_offers(uni, CFG, lambda s: None)
    assert prog.run_offseason(uni, CFG, lambda s: None)["ok"]
    assert uni["players"]["p_friend2"]["level"] == "pro"


def with_seats(uni, free):
    uni["slots"] = {league: {} for league in LEAGUE_SHAPE}
    for tid, team in uni["teams"].items():
        uni["slots"][team["league"]][tid] = [{"fid": f"{tid}-{k}", "name": f"Seat {tid}{k}", "claimed_by": None}
                                             for k in range(free.get(tid, 0))]
    for p in uni["players"].values():
        if p["friend"]:
            seat = {"fid": f"{p['id']}-seat", "name": p["name"], "claimed_by": p["id"]}
            uni["slots"][uni["teams"][p["team"]]["league"]][p["team"]].append(seat)
            p["slot"] = dict(seat, league=uni["teams"][p["team"]]["league"], team=p["team"])
    return uni


def test_moves_only_go_where_the_save_has_a_seat():
    uni, plan = build_universe()
    with_seats(uni, {"pn3": 1, "co2": 1})
    play_season(uni)
    prog.prepare_offers(uni, CFG, lambda s: None)
    assert prog.run_offseason(uni, CFG, lambda s: None)["ok"]
    drafted = uni["players"]["p_friend2"]
    assert drafted["level"] == "pro" and drafted["team"] == "pn3", drafted["team"]
    picks = [p for p in uni.get("draft", {}).get("1", []) if p["player"] == "p_friend2"]
    assert all(p["team"] == "pn3" for p in picks), "the draft names the team he lands on"
    assert uni["players"]["p_friend0"]["team"] in ("co0", "co2"), "college seats freed by a departing friend count"

    drafted["team"] = "pn0"
    try:
        prog.verify(uni, CFG)
        raise AssertionError("verify must check the real seats")
    except prog.OffseasonError as exc:
        assert "pn0" in str(exc) and "Friend 2" in str(exc), exc


def test_no_seat_anywhere_is_loud():
    uni, plan = build_universe()
    with_seats(uni, {"co2": 1})
    play_season(uni)
    prog.prepare_offers(uni, CFG, lambda s: None)
    try:
        prog.run_offseason(uni, CFG, lambda s: None)
        raise AssertionError("a friend with nowhere to go must stop the offseason")
    except SeatError as exc:
        assert "Friend 2" in str(exc) and "pro" in str(exc), exc


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
