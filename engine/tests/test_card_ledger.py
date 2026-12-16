"""Card payments: every deal pays under its own ledger key, a card is never open twice, and no card, summer or
coach payout can send a negative entry to the live ledger (the database would refuse it and stop the sync)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cv.adapters import outbound  # noqa: E402
from cv.season import cards, points  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402

DB = "db-1"


def card(cid, pts=2, moment="points_banked"):
    return {"id": cid, "level": ["prep"], "when": {"moment": moment}, "safe_option": "A", "title": cid, "body": "",
            "options": [{"id": "A", "label": "Bank it", "effects": {"points": pts}},
                        {"id": "B", "label": "Spend it", "effects": {"morale": 1}}]}


def player(pts=0):
    return {"id": "p1", "db_id": DB, "friend": True, "level": "prep", "status": "active", "points": pts, "fans": 0,
            "morale": 50, "ratings": {}, "name": "Cheezey Junior"}


def dealt(c, sim_id, p, sim_no):
    return cards.deal_card([c], p, sim_id, sim_no, [{"id": c["when"]["moment"], "weight": 1, "facts": {}}])


def test_two_deals_of_one_card_both_pay():
    p, c = player(), card("cc_189")
    old = {"key": "s1:p1:cc_189", "player_id": "p1", "card_id": "cc_189", "sim_id": "s1", "deadline_sim_no": 4,
           "status": "open", "safe": "A", "answer": None, "pending_answer": "A", "filled": cards.fill_card(c, {})}
    new = dict(old, key="s3:p1:cc_189", sim_id="s3", deadline_sim_no=6)
    uni = {"players": {"p1": p}, "ledger": {}}
    done = cards.settle([old, new], {"cc_189": c}, uni["players"], 5, "s5")
    for deal in done:
        points.post(uni, deal["points_entries"])
    assert len(done) == 2
    assert len(uni["ledger"]) == 2, f"each deal has its own payment: {sorted(uni['ledger'])}"
    assert p["points"] == 4 and points.balance(uni, "p1") == 4
    assert all(e["reason"] == "card:cc_189" for e in uni["ledger"].values()), "the ledger reason is still the card"


def test_old_saved_deal_without_a_key_still_settles():
    p, c = player(), card("cc_003", pts=3)
    saved = {"player_id": "p1", "card_id": "cc_003", "sim_id": "s1", "deadline_sim_no": 2, "status": "open",
             "answer": None, "pending_answer": "A"}
    uni = {"players": {"p1": p}, "ledger": {}}
    done = cards.settle([saved], {"cc_003": c}, uni["players"], 3, "s3")
    points.post(uni, done[0]["points_entries"])
    assert done[0]["status"] == "answered" and p["points"] == 3
    assert list(uni["ledger"]) == ["s3:p1:card:cc_003"], "an old deal keeps the old reference"


def test_an_open_card_is_not_dealt_again():
    p = player()
    pool = [card("cc_189"), card("cc_190")]
    first = cards.deal_card(pool, p, "s1", 1, [{"id": "points_banked", "weight": 1, "facts": {}}])
    deals = {first["key"]: first}
    for n in range(2, 12):
        cards.settle(list(deals.values()), {c["id"]: c for c in pool}, {"p1": p}, n, f"s{n}")
        deal = cards.deal_card(pool, p, f"s{n}", n, [{"id": "points_banked", "weight": 1, "facts": {}}])
        if deal:
            deals[deal["key"]] = deal
        open_ids = [d["card_id"] for d in deals.values() if d["status"] == "open"]
        assert len(open_ids) == len(set(open_ids)), f"sim {n}: the same card is open twice: {open_ids}"
    assert len(deals) >= 4, "cards keep coming once the old one is answered or expired"


def test_negative_card_points_make_no_payment():
    p = player()
    assert cards.apply_effects(p, {"points": -1}, "s5", "cc_bad") == []
    assert cards.apply_effects(p, {"points": "2"}, "s5", "cc_bad") == []
    assert [e["amount"] for e in cards.apply_effects(p, {"points": 2}, "s5", "cc_ok")] == [2]


def test_saved_bad_deal_against_zero_balance():
    p, c = player(0), card("cc_bad", pts=-1)
    saved = {"key": "s1:p1:cc_bad", "player_id": "p1", "card_id": "cc_bad", "sim_id": "s1", "deadline_sim_no": 2,
             "status": "open", "safe": "A", "answer": None, "pending_answer": "A", "filled": cards.fill_card(c, {})}
    uni = {"players": {"p1": p}, "ledger": {}, "db": {"sims": {}}}
    done = cards.settle([saved], {}, uni["players"], 3, "s3")
    points.post(uni, done[0]["points_entries"])
    assert done[0]["status"] == "answered" and uni["ledger"] == {} and p["points"] == 0


class Hub:
    def __init__(self, uni, gateway):
        self.uni, self.gateway = uni, gateway


def test_outbound_drops_a_negative_payout_and_sends_the_rest():
    gateway = MemoryGateway([{"id": DB, "status": "active", "points": 0}])
    good = points.make_entry("s3", "p1", "sim_pay", 10)
    bad = [points.make_entry("s3", "p1", "card:cc_bad", -1), points.make_entry("s3", "p1", "summer", -4),
           points.make_entry("s3", "p1", "coach_ask", -2)]
    uni = {"players": {"p1": player(0)}, "ledger": {e["key"]: e for e in [*bad, good]}}
    said = []
    real_print, outbound.print = print, lambda *a, **k: said.append(" ".join(map(str, a)))
    try:
        outbound.push_ledger(Hub(uni, gateway), 7)
        outbound.push_ledger(Hub(uni, gateway), 8)
    finally:
        outbound.print = real_print
    assert [k for (_, k) in gateway.ledger] == [good["key"]] and gateway.balances[DB] == 10
    assert all(not e.get("pushed") for e in bad) and uni["ledger"][good["key"]]["pushed"]
    assert len(said) == 3 and all(e["key"] in " ".join(said) for e in bad), said


def test_outbound_leaves_other_negative_entries_alone():
    gateway = MemoryGateway([{"id": DB, "status": "active", "points": 20}])
    spend = points.make_entry("s3", "p1", "respec", -5)
    uni = {"players": {"p1": player(20)}, "ledger": {spend["key"]: spend}}
    outbound.push_ledger(Hub(uni, gateway), 7)
    assert gateway.balances[DB] == 15 and spend["pushed"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_card_ledger")
