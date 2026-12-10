"""The daily runner on synthetic league.dat files: AI cuts, a move into the 20-team pro save, a move with no seat."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
import test_codec_synthetic as synth  # noqa: E402
from cv.adapters import hub as hubmod  # noqa: E402
from cv.adapters.bootstrap import is_reserve, new_universe  # noqa: E402
from cv.adapters.content import load_content  # noqa: E402
from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.adapters.guard import RosterGuard  # noqa: E402
from cv.adapters.savewriter import CodecSaveWriter  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.adapters.store import EngineStore  # noqa: E402
from cv.codec import LeagueDat, RATINGS, rehearsed_writes  # noqa: E402
from cv.codec.constants import DEPTH_SLOTS  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.store import JsonStore, MemoryGateway  # noqa: E402
from cv.store.rows import SKILLS, friend_from_row  # noqa: E402

QUIET = dict(sleep=lambda s: None, log=lambda *_: None)
DB_ID = "3f98e277-1111-4222-8333-444455556666"
PID = "p_3f98e277"
SHAPE = {"prep": ("CV_Prep", 4, 6), "college": ("CV_College", 4, 6), "pro": ("CV_Pro", 20, 3)}
CODE = {"prep": "PP", "college": "CO", "pro": "PR"}
ROWS = {league: [{"id": f"{CODE[league]}{n:02d}", "city": f"{league}{n}", "nickname": "Mice", "abbrev": f"{CODE[league]}{n:02d}",
                  "color": "#336699", "division": 1, "arena": ""} for n in range(1, teams + 1)]
        for league, (_, teams, _) in SHAPE.items()}


def build_league(cfg, league, no_seat_teams=()):
    name, teams, per_team = SHAPE[league]
    free = [(100 + teams * per_team + k, True) for k in range(4)]
    data, members = synth.build_save(teams=teams, per_team=per_team, free_agents=free)
    path = cfg.leaguedata / name / "league.dat"
    path.write_bytes(data)
    lg = LeagueDat.open(path)
    seats_per_team = 2 if league != "pro" else 1
    for team, ids in members.items():
        if team in no_seat_teams:
            continue
        for pid in ids[-seats_per_team:]:
            for rating in RATINGS:
                if rating not in ("3pUsage", "Fouling"):
                    lg.set(lg.by_id[pid], rating, 5)
    lg.save()


def friend_row(status="pending"):
    ratings = {k: 45 for k in SKILLS}
    ratings.update(JumpShot=62, **{"3pShot": 58, "3pUsage": 35, "Fouling": 30})
    return {"id": DB_ID, "first_name": "Cheezey", "last_name": "Junior", "jersey": 7, "position": "SG", "height_in": 76,
            "weight": 190, "avatar": {}, "status": status, "level": "prep", "team": None, "ratings": ratings,
            "sliders": {}, "points": 0, "path": None, "college_pick": None, "archetype": "sniper"}


class CodecGame(rfakes.FakeGame):
    def __init__(self, cfg, ai=None):
        super().__init__(cfg)
        self.ai = ai or {}

    def save(self):
        path = self.cfg.leaguedata / self.active / "league.dat"
        move = self.ai.pop(self.active, None)
        if move:
            with rehearsed_writes():
                lg = LeagueDat.open(path)
                move(lg)
                lg.save()
        self.calls.append(("save", self.active))
        return path


def cut_and_replace(fid_of):
    def move(lg):
        me = lg.by_id[fid_of()]
        team = me.team
        seat = next(p for p in lg.players if p.team == team and is_reserve(p))
        lg.release_groups({team: [me, seat]})
        fresh = [p.id for p in lg.players if p.team == -1 and not is_reserve(p) and p.id != fid_of()][:2]
        lg.sign_many([(lg.by_id[i], team) for i in fresh])
        move.seat, move.signed = seat.id, fresh
    return move


def setup(no_seat=None, ai=None, friend_status="pending"):
    cfg = rfakes.make_config(CV_PUBLISH="0", CV_HTML_EXPORT="0")
    for league in SHAPE:
        build_league(cfg, league, (no_seat or {}).get(league, ()))
    hubmod.reset_hubs()
    clock = {"now": datetime(2030, 10, 1, 19, 30, tzinfo=timezone.utc)}
    gateway = MemoryGateway([friend_row(friend_status)])
    hub = hubmod.install_hub(cfg, hubmod.Hub(cfg, kv=JsonStore(cfg.data_dir / "store"), gateway=gateway,
                                             content=load_content(cfg.repo), clock=lambda: clock["now"]))
    hub._uni = new_universe(cfg, ROWS)
    if friend_status == "active":
        hub._uni["players"][PID] = dict(friend_from_row(friend_row()), status="active")
    hub.save()
    parts = {"writer": CodecSaveWriter(cfg), "exporter": SiteExporter(cfg), "guard": RosterGuard(cfg)}
    for part in parts.values():
        part.rows = ROWS
    parts["guard"].roster_max = 7
    svc = rfakes.make_services(cfg, game=CodecGame(cfg, ai), season=SeasonAdapter(cfg), store=EngineStore(cfg),
                               writer=parts["writer"], exporter=parts["exporter"])
    svc.guard = parts["guard"]
    return cfg, hub, gateway, svc, clock


def run(svc, clock):
    clock["now"] += timedelta(days=1)
    return daily.run_daily(svc, force=True, **QUIET)


def save_of(cfg, league):
    return LeagueDat.open(cfg.leaguedata / SHAPE[league][0] / "league.dat")


def failures(svc):
    return [e["payload"] for e in svc.events.read() if e["type"] == "sim_failed"]


def depth(lg):
    return [bytes(lg.data[b:b + 2 + 2 * DEPTH_SLOTS]) for t in lg.teams().values() for b in t["depth_at"]]


def test_ai_cuts_a_friend_and_the_guard_puts_him_back():
    cfg, hub, gateway, svc, clock = setup()
    assert run(svc, clock) == 0
    friend = hub.uni["players"][PID]
    fid, team = friend["save"]["fid"], friend["save"]["team"]
    number = [r["id"] for r in ROWS["prep"]].index(team) + 1
    me = save_of(cfg, "prep").by_id[fid]
    assert me.name == "Cheezey Junior" and me.team == number and me.dob == friend["dob"]
    assert friend["last_focus"] == "shooting", "a friend who never picks a focus still trains"

    move = cut_and_replace(lambda: fid)
    svc.game.ai["CV_Prep"] = move
    assert run(svc, clock) == 0, failures(svc)
    lg = save_of(cfg, "prep")
    assert lg.by_id[fid].team == number and lg.by_id[fid].name == "Cheezey Junior", "the cut friend is back on his team"
    assert lg.by_id[move.seat].team == number, "the cut reserve seat is back"
    assert all(lg.by_id[i].team == -1 for i in move.signed), "the AI signings that took those places are gone"
    assert all(max(lg.by_id[i].values[k] for k in SKILLS if k != "Stamina") <= 2 for i in move.signed), \
        "free agents are defanged so the AI stops wanting them"
    seats = hub.uni["slots"]["prep"][team]
    assert any(s["claimed_by"] == PID and s["fid"] == fid for s in seats), "slots are rebuilt from the save"
    assert any(s["fid"] == move.seat and not s["claimed_by"] for s in seats)
    assert not failures(svc)


def test_a_signup_with_no_prep_seat_is_not_left_silently_pending():
    cfg, hub, gateway, svc, clock = setup(no_seat={"prep": (1, 2, 3, 4)})
    assert run(svc, clock) == 0
    assert hub.uni["players"][PID]["status"] == "pending"
    loud = [f for f in failures(svc) if f.get("player_id") == PID]
    assert loud and "waiting for a team" in loud[0]["error"], failures(svc)


def promote_to(hub, team):
    friend = hub.uni["players"][PID]
    friend.update(level="pro", team=team, class_year=1)
    hub.save()
    return friend


def test_drafted_friend_lands_in_the_twenty_team_pro_save_before_college_lets_go():
    cfg, hub, gateway, svc, clock = setup(friend_status="active")
    friend = hub.uni["players"][PID]
    friend.update(status="active", level="college", team="CO02")
    hub.save()
    assert run(svc, clock) == 0, failures(svc)
    college_fid = friend["save"]["fid"]
    assert save_of(cfg, "college").by_id[college_fid].name == "Cheezey Junior"
    before = depth(save_of(cfg, "pro"))

    promote_to(hub, "PR05")
    assert run(svc, clock) == 0, failures(svc)
    friend = hub.uni["players"][PID]
    pro = save_of(cfg, "pro")
    me = pro.by_id[friend["save"]["fid"]]
    assert friend["save"]["league"] == "pro" and me.name == "Cheezey Junior" and me.team == 5 and me.values["Inactive"] == 0
    assert depth(pro) == before, "nothing on the 20-team depth charts was written"
    seat = save_of(cfg, "college").by_id[college_fid]
    assert seat.name != "Cheezey Junior" and is_reserve(seat), "the college seat is handed back after the pro stamp"
    assert not friend.get("vacate_due") and not failures(svc)


def test_no_pro_seat_keeps_the_friend_in_college_and_says_so():
    cfg, hub, gateway, svc, clock = setup(no_seat={"pro": (5,)}, friend_status="active")
    friend = hub.uni["players"][PID]
    friend.update(status="active", level="college", team="CO02")
    hub.save()
    assert run(svc, clock) == 0
    college_fid = friend["save"]["fid"]
    promote_to(hub, "PR05")
    assert run(svc, clock) == 0
    friend = hub.uni["players"][PID]
    assert friend["save"]["league"] == "college", "no seat, no move"
    assert save_of(cfg, "college").by_id[college_fid].name == "Cheezey Junior", "his college seat was not vacated"
    loud = [f for f in failures(svc) if f.get("player_id") == PID]
    assert loud and "no reserve seat" in loud[0]["error"], failures(svc)


def test_pro_cut_friend_is_put_back_without_touching_depth():
    cfg, hub, gateway, svc, clock = setup(friend_status="active")
    friend = hub.uni["players"][PID]
    friend.update(status="active", level="pro", team="PR07")
    hub.save()
    assert run(svc, clock) == 0, failures(svc)
    old_fid = friend["save"]["fid"]
    with rehearsed_writes():
        lg = save_of(cfg, "pro")
        lg.release(lg.by_id[old_fid])
        lg.sign(next(p for p in lg.players if p.team == -1 and not is_reserve(p) and p.id != old_fid), 7)
        lg.save()
    before = depth(save_of(cfg, "pro"))
    report = svc.guard.protect(cfg.save_dir("pro"), "pro", "after")
    assert report["restored"] == ["Cheezey Junior"] and not report["failed"], report
    friend = hub.uni["players"][PID]
    pro = save_of(cfg, "pro")
    me = pro.by_id[friend["save"]["fid"]]
    assert me.name == "Cheezey Junior" and me.team == 7 and me.values["Inactive"] == 0 and me.values["JumpShot"] >= 62
    assert pro.by_id[old_fid].team == -1 and pro.by_id[old_fid].name != "Cheezey Junior"
    assert depth(pro) == before


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
