import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rfakes  # noqa: E402
from cv.adapters import friends as fr  # noqa: E402
from cv.adapters import outbound  # noqa: E402
from cv.adapters.bootstrap import new_universe  # noqa: E402
from cv.season import contracts as money  # noqa: E402
from cv.season import moves  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.season.seats import Seats, league_teams  # noqa: E402
from cv.season.util import rng_for  # noqa: E402
from cv.store import rows  # noqa: E402
from cv.store.gateway import MemoryGateway  # noqa: E402

CFG = prog.ProgressionConfig(seed="t", contracts=True)
BASE = new_universe(rfakes.make_config(CV_ENGINE="zengm"), seed="t")


def world(flag=True):
    uni = copy.deepcopy(BASE)
    uni["moves_enabled"] = flag
    fid = 50000
    for league in ("prep", "college", "pro"):
        for tid in league_teams(uni, league):
            uni["slots"].setdefault(league, {})[tid] = []
            for n in range(4):
                uni["slots"][league][tid].append({"fid": fid, "name": f"Open Seat {tid}{n}", "first": "Open",
                                                  "last": f"Seat {tid}{n}", "dob": "1/1/2000", "height": 74,
                                                  "weight": 185, "claimed_by": None})
                fid += 1
    return uni


def roster(uni, tid):
    return sorted((p for p in uni["players"].values() if p.get("team") == tid and p["status"] == "active"),
                  key=lambda p: p["id"])


def rate(p, value):
    p["ratings"] = {k: value for k in p["ratings"]}
    p["height"] = 78


def befriend(uni, tid, value=None, n=0):
    p = sorted((x for x in roster(uni, tid) if not x["friend"]), key=lambda x: x["id"])[n]
    p.update(friend=True, db_id=f"db-{p['id']}", class_year=1, age={"prep": 15, "college": 19, "pro": 26}[p["level"]],
             morale=50, fans=40, first=p["name"].split()[0], last=p["name"].split()[-1])
    if value is not None:
        rate(p, value)
    return p


def flatten(uni, tid, value, but=()):
    for p in roster(uni, tid):
        if p["id"] not in but and not p["friend"]:
            rate(p, value)
            p["class_year"], p["age"] = 1, {"prep": 15, "college": 19, "pro": 26}[p["level"]]


def watched(p, mpg=4.0, rank=11, buried=3):
    p["move_watch"] = dict(moves.fresh_watch(BASE["calendar"]["season"], p["team"]), buried=buried, mpg=mpg, rank=rank)
    p["depth"] = {"minutes_rank": rank, "mpg": mpg}


def ask(uni, p, offers, pick=None, ranks=()):
    season = uni["calendar"]["season"]
    uni.setdefault("move_requests", {})[p["id"]] = {
        "db_id": len(uni.get("move_requests", {})) + 1, "season": season, "level": p["level"],
        "kind": moves.KIND[p["level"]], "status": "offered", "from": p["team"], "pick": pick, "ranks": list(ranks),
        "pushed": "offered", "offers": [{"team": t, "score": 10 - i, "now": 12, "would_be": 3, "friends": []}
                                        for i, t in enumerate(offers)]}
    return uni["move_requests"][p["id"]]


def sim(kind="regular", news=()):
    return {"sim_id": f"s2026-{kind}-1", "league_phases": {"prep": kind, "college": kind, "pro": kind}, "news": list(news)}


def lines(*mins):
    return [{"min": m, "pts": 0} for m in mins]


def test_flag_off_is_a_no_op():
    uni = world(flag=False)
    prep = league_teams(uni, "prep")
    p = befriend(uni, prep[0], 30)
    p["depth"] = {"minutes_rank": 12, "mpg": 2.0}
    for _ in range(4):
        assert moves.step_watch(uni, sim(), {p["id"]: lines(2, 3)}) == {}
    assert "move_watch" not in p
    update = rows.player_update(dict(p, status="active", height=78, weight=200))
    assert "move_eligible" not in update and "move_watch" not in update
    ask(uni, p, [prep[1]], pick=prep[1])
    before = copy.deepcopy(uni)
    assert moves.make_offers(uni, CFG, ["prep"]) == []
    assert moves.step_transfers(uni, CFG) == {} and moves.step_trades(uni, CFG) == {}
    assert uni == before
    p["save"] = {"league": "prep", "team": prep[0], "slot": {"fid": 1}, "fid": 1, "name": p["name"], "dob": "1/1/2011",
                 "synced": {"ratings": dict(p["ratings"]), "potentials": dict(p["potentials"]),
                            "tendencies": dict(p.get("tendencies", {})), "height": p["height"]}}
    p["team"] = prep[1]
    assert not [c for c in fr.changes_for(uni, "prep") if c.id.startswith("reseat:")]
    uni["moves_enabled"] = True
    assert [c.kind for c in fr.changes_for(uni, "prep") if c.id.startswith("reseat:")] == ["stamp"]


def test_eligibility_counts_healthy_regular_sims_only():
    uni = world()
    p = befriend(uni, league_teams(uni, "prep")[0], 30)
    p["depth"] = {"minutes_rank": 11, "mpg": 5.0}
    hurt = [{"kind": "injury", "values": {"name": p["name"], "team": moves.full_name(uni["teams"][p["team"]])}}]
    steps = [(sim(), lines(5, 6), 1), (sim(news=hurt), lines(0, 0), 1), (sim("playoffs"), lines(1), 1),
             (sim(), [], 1), (sim(), lines(12, 13), 2)]
    for s, ls, want in steps:
        moves.step_watch(uni, s, {p["id"]: ls})
        assert p["move_watch"]["buried"] == want, (s, p["move_watch"])
        assert not p["move_watch"]["eligible"]
    moves.step_watch(uni, sim(), {p["id"]: lines(8)})
    w = p["move_watch"]
    assert w["buried"] == 3 and w["eligible"] and w["last"] == [5.5, 12.5, 8.0]
    assert rows.player_update(dict(p, status="active"))["move_eligible"] is True
    moves.step_watch(uni, sim(), {p["id"]: lines(20, 22)})
    assert p["move_watch"]["buried"] == 0 and not p["move_watch"]["eligible"]
    for _ in range(3):
        moves.step_watch(uni, sim(), {p["id"]: lines(4)})
    assert p["move_watch"]["eligible"]
    p["depth"]["minutes_rank"] = 8
    moves.step_watch(uni, sim(), {p["id"]: lines(4)})
    assert not p["move_watch"]["eligible"], "in the top 8 in minutes is not buried"
    p["depth"]["minutes_rank"] = 12
    p["class_year"] = 4
    moves.step_watch(uni, sim(), {p["id"]: lines(4)})
    assert not p["move_watch"]["eligible"], "seniors are leaving anyway"
    p["class_year"] = 1
    p["team"] = league_teams(uni, "prep")[1]
    moves.step_watch(uni, sim(), {p["id"]: lines(4)})
    assert p["move_watch"]["buried"] == 1, "a new team starts the count over"


def test_watch_pauses_only_for_his_own_injury():
    uni = world()
    prep, college = league_teams(uni, "prep"), league_teams(uni, "college")
    p = befriend(uni, prep[0], 30)
    p["depth"] = {"minutes_rank": 11, "mpg": 5.0}
    p["save"] = {"league": "prep", "fid": 777, "name": p["name"]}
    mine = moves.full_name(uni["teams"][prep[0]])

    def hurt(**values):
        return [{"kind": "injury", "values": dict(name=p["name"], injury="Sprained Ankle", weeks=2, **values)}]
    cases = [
        (hurt(fid="901", league="college", team=moves.full_name(uni["teams"][college[0]])), 1, "same name, other league"),
        (hurt(fid="778", league="prep", team=mine), 1, "same name, same team, another seat"),
        (hurt(fid="?", league="prep", team=mine), 1, "an unknown seat is nobody"),
        (hurt(team=moves.full_name(uni["teams"][prep[1]])), 1, "old news, other team"),
        (hurt(fid="777", league="prep", team=mine), 0, "his own seat"),
        (hurt(team=mine), 0, "old news, his name on his team"),
    ]
    for news, want, why in cases:
        p["move_watch"] = moves.fresh_watch(moves.season_of(uni), p["team"])
        moves.step_watch(uni, sim(news=news), {p["id"]: lines(4)})
        assert p["move_watch"]["buried"] == want, (why, p["move_watch"])


def test_sync_charges_mood_once_and_sees_withdrawals():
    uni = world()
    p = befriend(uni, league_teams(uni, "college")[0], 30)
    row = {"id": 7, "player_id": p["db_id"], "season": 2026, "level": "college", "kind": "portal", "status": "open",
           "prefs": [], "pick": None}
    moves.sync_requests(uni, [row])
    moves.sync_requests(uni, [row])
    assert p["morale"] == 47 and uni["move_requests"][p["id"]]["status"] == "open"
    assert [e["type"] for e in uni["events"]].count("move_request") == 1
    moves.sync_requests(uni, [dict(row, status="withdrawn")])
    assert uni["move_requests"][p["id"]]["status"] == "withdrawn" and p["morale"] == 47
    p["move_watch"] = dict(moves.fresh_watch(2026, p["team"]), buried=3, rank=12)
    assert not moves.can_ask(uni, p), "once per season, withdrawn or not"


def test_offers_need_a_path_to_minutes_and_protect_friends():
    uni = world()
    prep = league_teams(uni, "prep")
    mover = befriend(uni, prep[0], 60)
    flatten(uni, prep[0], 80)
    open_team, guarded, buried_deep = prep[1], prep[2], prep[3]
    for tid in prep[1:]:
        flatten(uni, tid, 80)
    flatten(uni, open_team, 20)
    keep = roster(uni, guarded)
    for p in keep[:6]:
        rate(p, 90)
    rate(keep[6], 58)
    flatten(uni, guarded, 20, but={x["id"] for x in keep[:7]})
    guard = befriend(uni, guarded, 55, n=7)
    seats = Seats(uni, CFG)
    assert moves.depth_rank(guard, seats.rosters[guarded]) == 8
    assert moves.depth_rank(mover, seats.rosters[guarded]) == 7
    found = {t: (now, there) for t, now, there in moves.candidates(uni, CFG, mover, seats)}
    assert guarded not in found, "rule 3: he would push a friend from 8th to 9th"
    assert open_team in found and found[open_team][1] == 1 and found[open_team][0] > 7
    assert buried_deep not in found, "no path to minutes, no offer"
    watched(mover)
    req = ask(uni, mover, [])
    req["status"] = "open"
    assert moves.make_offers(uni, CFG, ["prep"]) == [mover["id"]]
    assert [o["team"] for o in req["offers"]] == [open_team] and req["offers"][0]["would_be"] == 1
    assert any(e["type"] == "transfer_offers" for e in uni["events"])


def test_clash_goes_to_the_more_buried_then_a_seeded_draw():
    def setup(mpg_a, mpg_b, flip=False):
        uni = world()
        prep = league_teams(uni, "prep")
        a, b = befriend(uni, prep[0], 40), befriend(uni, prep[1], 40)
        watched(a, mpg=mpg_a, rank=12)
        watched(b, mpg=mpg_b, rank=12)
        order = [(b, [prep[2], prep[3]]), (a, [prep[2], prep[4]])] if flip else [(a, [prep[2], prep[4]]), (b, [prep[2], prep[3]])]
        for p, teams in order:
            ask(uni, p, teams, pick=prep[2])
        out = moves.step_transfers(uni, CFG)
        return uni, a, b, prep, out

    uni, a, b, prep, out = setup(2.0, 6.0)
    assert a["team"] == prep[2] and b["team"] == prep[3], "the more buried one wins, the other takes his next pick"
    assert sorted(out["moved"]) == sorted([a["id"], b["id"]])
    assert uni["move_requests"][a["id"]]["status"] == "moved" and moves.incoming(uni, 2026) == [prep[2], prep[3]]
    assert any(n["kind"] == "transfer" for n in uni["news"])
    assert a["move_watch"]["buried"] == 0 and a["moved_levels"] == ["prep"]
    uni, a, b, prep, _ = setup(6.0, 2.0)
    assert b["team"] == prep[2] and a["team"] == prep[4]
    first = setup(5.0, 5.0)
    second = setup(5.0, 5.0, flip=True)
    assert (first[1]["team"], first[2]["team"]) == (second[1]["team"], second[2]["team"]), "ties never go first come"
    assert prep[2] in (first[1]["team"], first[2]["team"])


def test_no_pick_means_he_stays_and_the_cost_stands():
    uni = world()
    prep = league_teams(uni, "prep")
    p = befriend(uni, prep[0], 40)
    watched(p)
    req = ask(uni, p, [prep[1]])
    moves.step_transfers(uni, CFG)
    assert p["team"] == prep[0] and req["status"] == "stayed" and req["result"]["reason"] == "no_pick"
    assert any(e["type"] == "move_denied" for e in uni["events"])
    late = befriend(uni, prep[5], 40)
    req = ask(uni, late, [])
    req["status"] = "open"
    moves.step_transfers(uni, CFG)
    assert req["status"] == "stayed" and req["result"]["reason"] == "too_late"


def pro_case(seed):
    uni = world()
    cfg = prog.ProgressionConfig(seed=seed, contracts=True)
    pro = league_teams(uni, "pro")
    p = befriend(uni, pro[0])
    watched(p)
    seats = Seats(uni, cfg)
    teams = [t for t in pro[1:] if moves.trade_partner(uni, cfg, p, t, seats)][:3]
    assert teams, "some team can take his contract"
    ask(uni, p, teams, ranks=teams[1:2])
    return uni, cfg, p, teams


def test_pro_roll_is_seeded_and_replays_the_same():
    seeds = {}
    for n in range(40):
        seed = f"s{n}"
        hit = rng_for(seed, "trade", 2026, pro_case("t")[2]["id"]).random() < moves.TRADE_ODDS
        seeds.setdefault(hit, seed)
        if len(seeds) == 2:
            break
    for hit, seed in seeds.items():
        uni, cfg, p, teams = pro_case(seed)
        twin = copy.deepcopy(uni)
        out, again = moves.step_trades(uni, cfg), moves.step_trades(twin, cfg)
        assert out == again and uni["players"] == twin["players"] and uni["move_requests"] == twin["move_requests"]
        req = uni["move_requests"][p["id"]]
        if hit:
            assert req["status"] == "moved" and p["team"] == teams[1], "his ranked team first"
        else:
            assert req["status"] == "stayed" and req["result"]["reason"] == "no_deal" and p["team"] == req["from"]


def test_trade_keeps_the_cap_and_roster_sizes():
    seed = next(f"s{n}" for n in range(60)
                if rng_for(f"s{n}", "trade", 2026, pro_case("t")[2]["id"]).random() < moves.TRADE_ODDS)
    uni, cfg, p, teams = pro_case(seed)
    season, old = 2026, p["team"]
    before = {t: (len(roster(uni, t)), money.payroll(roster(uni, t), season + 1)) for t in league_teams(uni, "pro")}
    mine = moves.dress(p)
    moves.step_trades(uni, cfg)
    new = p["team"]
    assert new != old
    partner = next(x for x in roster(uni, old) if x.get("history") and x["history"][-1].get("event") == "traded")
    assert not partner["friend"] and moves.dress(partner) <= mine
    for t in (old, new):
        size, pay = before[t]
        assert len(roster(uni, t)) == size
        assert money.payroll(roster(uni, t), season + 1) <= max(money.CAP, pay)
    assert any(e["type"] == "trade" for e in uni["events"]) and any(n["kind"] == "trade" for n in uni["news"])


def test_full_offseason_runs_the_new_steps():
    uni = world()
    prep = league_teams(uni, "prep")
    p = befriend(uni, prep[0], 40)
    watched(p)
    ask(uni, p, [prep[1]], pick=prep[1])
    uni["calendar"]["phase"] = "offseason"
    out = prog.run_offseason(uni, CFG, save=lambda *a: None)
    assert out["ok"] and uni["players"][p["id"]]["team"] == prep[1], "the journal works on a copy"
    journal = uni["journal"]["offseason:2026"]
    assert journal["transfers"]["result"]["moved"] == [p["id"]] and "trades" in journal
    off = world(flag=False)
    q = off["players"][p["id"]] = copy.deepcopy(p)
    q["team"] = prep[0]
    off["calendar"]["phase"] = "offseason"
    prog.run_offseason(off, CFG, save=lambda *a: None)
    assert off["journal"]["offseason:2026"]["transfers"]["result"] == {}


def test_reseat_moves_the_claim_to_the_new_team():
    uni = world()
    prep = league_teams(uni, "prep")
    p = befriend(uni, prep[0], 40)
    fr.claim_slot(uni, p, "prep", prep[0])
    old_fid = p["slot"]["fid"]
    p["save"] = {"league": "prep", "team": prep[0], "slot": dict(p["slot"]), "fid": old_fid, "name": p["name"],
                 "dob": "1/1/2011", "synced": {"ratings": dict(p["ratings"]), "potentials": dict(p["potentials"]),
                                               "tendencies": dict(p.get("tendencies", {})), "height": p["height"]}}
    p["team"] = prep[1]
    change = next(c for c in fr.changes_for(uni, "prep") if c.payload["pid"] == p["id"])
    assert change.kind == "stamp" and change.id.startswith("reseat:")
    fr.finish_change(uni, change.kind, change.payload)
    claims = {tid: [s["fid"] for s in slots if s["claimed_by"] == p["id"]] for tid, slots in uni["slots"]["prep"].items()}
    assert claims[prep[0]] == [] and len(claims[prep[1]]) == 1
    assert p["save"]["team"] == prep[1] and p["save"]["fid"] != old_fid
    assert not [c for c in fr.changes_for(uni, "prep") if c.payload["pid"] == p["id"] and c.kind == "stamp"]


def test_offers_and_results_reach_the_gateway():
    uni = world()
    p = befriend(uni, league_teams(uni, "prep")[0], 40)
    gw = MemoryGateway()
    gw.moves[9] = {"id": 9, "player_id": p["db_id"], "season": 2026, "level": "prep", "kind": "transfer",
                   "status": "open", "prefs": [], "pick": None}
    hub = type("Hub", (), {"uni": uni, "gateway": gw})()
    moves.sync_requests(uni, gw.move_requests(2026))
    req = uni["move_requests"][p["id"]]
    req.update(status="offered", offers=[{"team": "X", "score": 1, "now": 11, "would_be": 4, "friends": ["Bo"]}])
    outbound.push_moves(hub, 5)
    outbound.push_moves(hub, 5)
    assert gw.moves[9]["status"] == "offered" and len(gw.transfer_offers) == 1
    offer = next(iter(gw.transfer_offers.values()))
    assert offer["request_id"] == 9 and offer["details"]["would_be"] == 4 and offer["details"]["friends"] == ["Bo"]
    gw.moves[9]["status"] = "withdrawn"
    req["status"] = "stayed"
    outbound.push_moves(hub, 6)
    assert gw.moves[9]["status"] == "withdrawn", "the engine never writes over a withdrawal"
    uni["moves_enabled"] = False
    gw.moves[9]["status"] = "open"
    req["status"] = "moved"
    outbound.push_moves(hub, 7)
    assert gw.moves[9]["status"] == "open", "nothing is pushed with the switch off"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
