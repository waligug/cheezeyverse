"""Player and card writes are stamped only once the database hands back that row with what was sent."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cv.adapters import outbound  # noqa: E402
from cv.store.gateway import RestGateway  # noqa: E402
from test_write_acks import DB, FakeRest, hub  # noqa: E402


def stops(fn, *a):
    try:
        fn(*a)
    except RuntimeError as exc:
        return str(exc)
    raise AssertionError(f"{fn.__name__} should have stopped")


def test_a_dropped_player_write_is_not_stamped():
    for dropped in (lambda u: None, lambda u: {}):
        h = hub()
        h.gateway.update_players = dropped
        assert "player" in stops(outbound.push_players, h)
        assert not h.uni["players"]["p_1"].get("pushed_state")


def test_a_player_write_with_other_values_is_not_stamped():
    h = hub()
    real = h.gateway.update_players
    h.gateway.update_players = lambda u: {pid: dict(row, fans=1080) for pid, row in real(u).items()}
    assert "fans" in stops(outbound.push_players, h)
    assert not h.uni["players"]["p_1"].get("pushed_state")
    h.gateway.update_players = real
    outbound.push_players(h)
    assert h.uni["players"]["p_1"].get("pushed_state")


def test_a_reply_with_other_ratings_or_sliders_is_not_stamped():
    for field, bad in (("ratings", {}), ("sliders", {"threes": 0}), ("height_in", 70), ("fan_split", None)):
        h = hub()
        h.uni["players"]["p_1"]["fan_split"] = {"home": 1, "local": 2, "national": 3}
        real = h.gateway.update_players
        h.gateway.update_players = lambda u, real=real, field=field, bad=bad: {
            pid: dict(row, **{field: bad}) for pid, row in real(u).items()}
        assert field in stops(outbound.push_players, h), field
        assert not h.uni["players"]["p_1"].get("pushed_state"), field


def test_a_reply_that_writes_numbers_as_decimals_still_counts():
    h = hub()
    real = h.gateway.update_players
    h.uni["players"]["p_1"]["respec_until"] = "2031-01-01T00:00:00+00:00"
    h.gateway.update_players = lambda u: {pid: dict(row, ratings={k: float(v) for k, v in row["ratings"].items()},
                                                    respec_until="2030-12-31T19:00:00-05:00")
                                          for pid, row in real(u).items()}
    outbound.push_players(h)
    assert h.uni["players"]["p_1"].get("pushed_state")


def test_rest_player_receipts_come_from_the_patched_rows():
    rest = FakeRest()
    rest.rows.append({"id": DB, "fans": 1000})
    gw = RestGateway(rest)
    assert gw.update_players({DB: {"fans": 1040}, "gone": {"fans": 5}}) == {DB: {"id": DB, "fans": 1040}}


def card_hub(**gw_faults):
    h = hub(deals={"d1": {"player_id": "p_1", "card_id": "c1", "sim_id": "s2", "status": "open", "deadline_sim_no": 3,
                          "filled": {"title": "T", "body": "B", "options": []}}})
    h.content.update(challenges={}, cards={})
    h.uni["players"]["p_1"]["challenge_offers"] = []
    for name, fake in gw_faults.items():
        setattr(h.gateway, name, fake)
    return h


def test_a_missing_card_id_stops_before_the_checkpoint():
    h = card_hub(put_deals=lambda rows: {})
    assert "card" in stops(outbound.push_offers_and_deals, h, 1, 2, "s1", "s2")
    assert not h.uni["deals"]["d1"].get("db_id")
    h = card_hub()
    outbound.push_offers_and_deals(h, 1, 2, "s1", "s2")
    assert h.uni["deals"]["d1"]["db_id"]


def test_an_unconfirmed_card_resolution_is_not_flagged():
    h = card_hub()
    outbound.push_offers_and_deals(h, 1, 2, "s1", "s2")
    h.uni["deals"]["d1"].update(status="answered", answer="a")
    h.gateway.resolve_deals = lambda rows: set()
    assert "card" in stops(outbound.push_offers_and_deals, h, 1, 2, "s1", "s2")
    assert not h.uni["deals"]["d1"].get("db_resolved")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
