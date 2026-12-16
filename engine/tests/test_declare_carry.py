"""Review 4, finding 4: a draft call counts only for the offseason sim it was made for, and the reset after the draft
is written back even though the engine never sent the call itself."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_e2e_fake_game as e2e  # noqa: E402
import test_recovery as rec  # noqa: E402
from cv.adapters import outbound  # noqa: E402
from cv.season import progression  # noqa: E402
from cv.store import rows  # noqa: E402

ROW = {"id": "uuid-9", "first_name": "Fred", "last_name": "Rook", "position": "PG", "height_in": 74, "weight": 180,
       "jersey": 3, "ratings": {}, "sliders": {"threes": 0}}


def friend_at(row, sim):
    friend = rows.friend_from_row(ROW)
    friend.update(status="active", level="college", team="ALB", class_year=1)
    rows.sync_from_row(friend, row, None, claimed_sim=sim)
    return friend


def sent(friend):
    update, stamp = outbound.player_payload(friend)
    friend["pushed_state"] = stamp
    return update or {}


def test_a_call_counts_only_for_the_sim_it_was_made_for():
    assert friend_at(dict(ROW, declare_early=True, declare_sim_id=10), 10)["declare_early"] is True
    assert friend_at(dict(ROW, declare_early=True, declare_sim_id=10), 11)["declare_early"] is False
    assert friend_at(dict(ROW, declare_early=True, declare_sim_id=None), 10)["declare_early"] is False  # from before the upgrade


def test_the_reset_after_the_draft_is_written():
    friend = friend_at(dict(ROW, declare_early=False), 9)
    sent(friend)
    rows.sync_from_row(friend, dict(ROW, declare_early=True, declare_sim_id=10), None, claimed_sim=10)
    progression.step_reset_records({"teams": {}, "players": {friend["id"]: friend}}, None)
    assert sent(friend).get("declare_early") is False


def test_an_old_flag_is_not_used_and_is_cleared():
    friend = friend_at(dict(ROW, declare_early=False), 9)
    sent(friend)
    rows.sync_from_row(friend, dict(ROW, declare_early=True, declare_sim_id=3), None, claimed_sim=20)
    assert friend["declare_early"] is False
    assert sent(friend).get("declare_early") is False


def test_what_the_engine_left_alone_is_not_sent():
    friend = friend_at(dict(ROW, declare_early=True, declare_sim_id=10), 10)
    friend["pushed_state"] = None
    update = sent(friend)
    assert "declare_early" not in update and "sliders" not in update, update


def test_the_engine_tells_the_site_the_class_year():
    assert rows.player_update(friend_at(dict(ROW), 1))["class_year"] == 1


def test_a_flag_from_an_earlier_sim_never_reaches_the_draft_and_is_cleared():
    w = rec.world()
    rec.run_clean(w)
    g, hub = w["gateway"], w["hub"]
    done = next(i for i, s in sorted(g.sims.items()) if s["status"] == "done")
    g.players[e2e.FRIEND_DB_ID].update(declare_early=True, declare_sim_id=done)
    rec.run_clean(w)
    friend = next(p for p in hub.uni["players"].values() if p.get("db_id") == e2e.FRIEND_DB_ID)
    assert friend["declare_early"] is False and hub.uni["declares"] == []
    assert g.players[e2e.FRIEND_DB_ID]["declare_early"] is False


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
    print("declare carry tests ok")
