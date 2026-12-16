"""Every outbound write: a failed request and a lost reply (the write landed, the answer did not) each end with the
row written exactly once and the engine's "sent" flags set only once the write was acknowledged."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cv.adapters import outbound  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402
from cv.store.gateway import RestGateway  # noqa: E402

DB = "d-1"
MODES = ("fail", "lost")


class Lost(ConnectionError):
    pass


def fault(obj, name, mode):
    """The next call to obj.name fails before it lands ("fail") or lands and then loses its reply ("lost")."""
    real = getattr(obj, name)

    def once(*a, **k):
        setattr(obj, name, real)
        if mode == "fail":
            raise Lost(f"{name}: request failed")
        real(*a, **k)
        raise Lost(f"{name}: reply lost")
    setattr(obj, name, once)


class Hub:
    def __init__(self, uni, gateway):
        self.uni, self.gateway, self.content = uni, gateway, {"college_pitches": {}}


def friend(**extra):
    return {"id": "p_1", "db_id": DB, "friend": True, "name": "Cheezey Junior", "pos": "SG", "status": "active",
            "level": "college", "team": "T1", "height": 76, "fans": 1000, "morale": 50, "sliders": {"threes": 1},
            "ratings": {"JumpShot": 60}, "tendencies": {"3pUsage": 30}, **extra}


def hub(**uni):
    gw = MemoryGateway([{"id": DB, "status": "active", "fans": 1000}])
    base = {"players": {"p_1": friend()}, "teams": {"T1": {"name": "Tigers"}, "T2": {"name": "Owls"}}, "offers": {}}
    return Hub({**base, **uni}, gw)


def raises(fn, *a):
    try:
        fn(*a)
    except Lost:
        return
    raise AssertionError(f"{fn.__name__} should have failed")


def test_college_offers():
    for mode in MODES:
        h = hub(offers={"p_1": {"options": [{"team": "T1", "score": 3}, {"team": "T2", "score": 1}]}})
        fault(h.gateway, "put_college_offers", mode)
        raises(outbound.push_college_offers, h, 7)
        assert not h.uni["offers"]["p_1"].get("pushed"), f"{mode}: marked sent before the write was acknowledged"
        outbound.push_college_offers(h, 7)
        assert sorted(k[1] for k in h.gateway.college) == ["T1", "T2"], f"{mode}: {h.gateway.college}"
        assert h.uni["offers"]["p_1"]["pushed"]


def test_contract_offers():
    for mode in MODES:
        h = hub(contract_offers={"p_1": {"season": 2031, "options": [{"team": "T1", "salary": 9, "years": 2}]}})
        fault(h.gateway, "put_contract_offers", mode)
        raises(outbound.push_contract_offers, h, 7)
        assert not h.uni["contract_offers"]["p_1"].get("pushed"), mode
        outbound.push_contract_offers(h, 7)
        assert list(h.gateway.contracts) == [(DB, 2031, "T1")] and h.uni["contract_offers"]["p_1"]["pushed"], mode


def move_hub():
    offer = {"team": "T2", "now": 1, "would_be": 2, "friends": [], "score": 5}
    h = hub(moves_enabled=True, move_requests={"p_1": {"db_id": 5, "season": 2031, "kind": "transfer", "offers": [offer],
                                                         "status": "offered"}})
    h.gateway.moves[5] = {"id": 5, "season": 2031, "status": "open"}
    return h


def test_move_flags():
    for name in ("put_transfer_offers", "update_move_requests"):
        for mode in MODES:
            h = move_hub()
            req = h.uni["move_requests"]["p_1"]
            fault(h.gateway, name, mode)
            raises(outbound.push_moves, h, 7)
            if name == "put_transfer_offers":
                assert not req.get("offers_pushed"), f"{name} {mode}: offers flagged before acknowledgement"
            assert req.get("pushed") != "offered", f"{name} {mode}: status flagged before acknowledgement"
            outbound.push_moves(h, 7)
            assert list(h.gateway.transfer_offers) == [(DB, 2031, "T2")], f"{name} {mode}"
            assert h.gateway.moves[5]["status"] == "offered" and req["offers_pushed"] and req["pushed"] == "offered"


def test_player_rows():
    for mode in MODES:
        h = hub()
        p = h.uni["players"]["p_1"]
        outbound.push_players(h)
        p["fans"] += 40  # ratings unchanged: the reviewer's empty retry
        fault(h.gateway, "update_players", mode)
        raises(outbound.push_players, h)
        outbound.push_players(h)
        assert h.gateway.players[DB]["fans"] == 1040, f"{mode}: the retry sent nothing"
        p["ratings"]["JumpShot"] = 61
        fault(h.gateway, "update_players", mode)
        raises(outbound.push_players, h)
        assert p["ratings_last"]["JumpShot"] == 60, f"{mode}: previous ratings moved before acknowledgement"
        outbound.push_players(h)
        row = h.gateway.players[DB]
        assert row["ratings"]["JumpShot"] == 61 and row["ratings_prev"]["JumpShot"] == 60, f"{mode}: {row}"
        assert p["ratings_last"]["JumpShot"] == 61


def test_player_owned_fields_are_not_written_back_stale():
    h = hub()
    p = h.uni["players"]["p_1"]
    p["respec_until"] = "2031-01-01T00:00:00+00:00"
    outbound.push_players(h)
    row = h.gateway.players[DB]
    assert row["declare_early"] is False and row["sliders"] == {"threes": 1}
    row.update(declare_early=True, sliders={"threes": 0}, respec_until=None)  # the friend acts on the site mid-run
    p["fans"] += 25
    outbound.push_players(h)
    assert row["fans"] == 1025, "the engine's own fields still go out"
    assert row["declare_early"] is True, "an early declaration made after the claim was erased"
    assert row["sliders"] == {"threes": 0}, "sliders the friend reset were written back"
    assert row["respec_until"] is None, "a used respec was handed back"
    p["declare_early"] = True  # the next claim reads the declaration; the rollover then clears it
    outbound.push_players(h)
    p["declare_early"], p["sliders"] = False, {"threes": -1}
    outbound.push_players(h)
    assert row["declare_early"] is False and row["sliders"] == {"threes": -1}, "the engine's own changes still go out"


def test_legacy_stamp_still_protects_owned_fields():
    h = hub()
    p = h.uni["players"]["p_1"]
    outbound.push_players(h)
    old = json.loads(p["pushed_state"])
    p.pop("pushed_owned", None)
    p["pushed_state"] = json.dumps(old, sort_keys=True)  # a universe saved by the old code
    h.gateway.players[DB]["declare_early"] = True
    p["fans"] += 1
    outbound.push_players(h)
    assert h.gateway.players[DB]["declare_early"] is True


class FakeRest:
    """cv2_sims only: enough PostgREST for schedule_sim and begin_sim."""

    def __init__(self):
        self.rows, self.lose = [], 0

    def _match(self, row, match, extra):
        ok = all(str(row.get(k)) == str(v) for k, v in (match or {}).items())
        for k, v in (extra or {}).items():
            ok = ok and str(row.get(k)) in v[len("in.("):-1].split(",")
        return ok

    def select(self, table, match=None, columns="*", order=None, limit=None, extra=None):
        out = [dict(r) for r in sorted(self.rows, key=lambda r: r["id"]) if self._match(r, match, extra)]
        return out[:limit] if limit else out

    def insert(self, table, rows, conflict=None, ignore=False, returning=False):
        row = dict(rows, id=len(self.rows) + 1)
        self.rows.append(row)
        if self.lose:
            self.lose -= 1
            raise Lost("insert reply lost")
        return [dict(row)]

    def patch(self, table, match, body, extra=None):
        changed = [r for r in self.rows if self._match(r, match, extra)]
        for r in changed:
            r.update(body)
        return [dict(r) for r in changed]

    def rpc(self, name, args):
        """The two sim functions as db/functions_windows.sql has them, on the real clock: a null time is due."""
        from datetime import datetime, timedelta, timezone
        row = next((r for r in self.rows if r["id"] == args["p_id"]), None)
        if name == "cv2_claim_sim":
            if not row or row["status"] != "scheduled":
                raise RuntimeError("supabase POST rpc/cv2_claim_sim 400: not_scheduled")
            want = (args["p_kind"], args["p_season"], args["p_number"], args["p_seq"], args["p_scheduled_at"])
            if (row["kind"], row["season"], row["number"], row.get("seq"), row.get("scheduled_at")) != want:
                raise RuntimeError("supabase POST rpc/cv2_claim_sim 400: changed")
            if any(r["status"] == "running" for r in self.rows):
                raise RuntimeError("supabase POST rpc/cv2_claim_sim 400: other_running")
            at = row.get("scheduled_at")
            if at and not args.get("p_force") and datetime.now(timezone.utc) < \
                    datetime.fromisoformat(at) - timedelta(seconds=args.get("p_early_seconds", 300)):
                raise RuntimeError("supabase POST rpc/cv2_claim_sim 400: not_due")
            row.update(status="running", started_at="now", summary={"run": args["p_run"]})
            return [dict(row)]
        if name == "cv2_finish_sim":
            if args["p_status"] not in ("done", "failed"):
                raise RuntimeError("supabase POST rpc/cv2_finish_sim 400: bad_status")
            if not row or row["status"] != "running":
                raise RuntimeError("supabase POST rpc/cv2_finish_sim 400: not_running")
            if (row.get("summary") or {}).get("run") != args["p_run"]:
                raise RuntimeError("supabase POST rpc/cv2_finish_sim 400: not_owner")
            nxt = next((r for r in self.rows if r["status"] == "scheduled"), None)
            if args.get("p_next_id") is not None:
                if not nxt or nxt["id"] != args["p_next_id"]:
                    raise RuntimeError("supabase POST rpc/cv2_finish_sim 400: bad_next")
                nxt["scheduled_at"] = nxt.get("scheduled_at") or args["p_next_at"]
            row.update(status=args["p_status"], summary=dict(args["p_summary"], run=args["p_run"]), finished_at="now")
            return {"finished": True, "next_id": nxt and nxt["id"], "next_at": nxt and nxt.get("scheduled_at"),
                    "moved": False}
        raise RuntimeError(f"supabase POST rpc/{name} 404: PGRST202")


def test_schedule_insert_is_safe_to_repeat():
    rest = FakeRest()
    gw = RestGateway(rest)
    rest.lose = 1
    sid = gw.schedule_sim("regular", 2030, 2, "2030-10-02T00:00:00+00:00", 3)
    assert gw.schedule_sim("regular", 2030, 2, "2030-10-02T00:00:00+00:00", 3) == sid
    assert [r["id"] for r in rest.rows if r["status"] == "scheduled"] == [sid], rest.rows
    assert rest.rows[0]["seq"] == 3
    rest.rows.append({"id": 9, "status": "scheduled", "kind": "regular", "season": 2030, "number": 3, "seq": 4})
    assert gw.schedule_sim("regular", 2030, 3, None, 4) == 9, "the row for that sim wins over an older one"
    mem = MemoryGateway()
    a = mem.schedule_sim("regular", 2030, 2, None, 3)
    assert mem.schedule_sim("regular", 2030, 2, None, 3) == a and len(mem.sims) == 1


def test_plain_insert_not_resent_when_the_database_may_have_run_it():
    from cv.store import rest
    waits, rest.RETRY_WAITS = rest.RETRY_WAITS, (0, 0, 0)

    class Resp:
        def __init__(self, code):
            self.status_code, self.text = code, "[]"

        def json(self):
            return []

    class Http:
        def __init__(self, codes):
            self.codes, self.calls = list(codes), 0

        def request(self, *a, **k):
            self.calls += 1
            return Resp(self.codes.pop(0))
    try:
        for code, calls in ((502, 1), (520, 1), (522, 2), (429, 2)):
            client = rest.HttpRest("http://x", "k", session=Http([code, 201]))
            try:
                client.insert("cv2_sims", {"status": "scheduled"}, returning=True)
            except RuntimeError:
                pass
            assert client.http.calls == calls, f"{code}: sent {client.http.calls} times"
    finally:
        rest.RETRY_WAITS = waits


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_write_acks")
