import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards  # noqa: E402
from cv.store import rows  # noqa: E402

CARD = {"id": "cc_x", "safe_option": "a", "options": [
    {"id": "a", "label": "Stay quiet", "result": "Nobody notices.", "lesson": "Quiet is safe.", "effects": {"points": 2}},
    {"id": "b", "label": "Do the dance", "result": "The gym loses it.", "lesson": "Crowds remember fun.",
     "effects": {"points": 4, "fans": 40, "ratings": {"Passing": 1}}},
    {"id": "c", "label": "Skip the fans", "result": "Kids are sad.", "lesson": "Wave back.", "effects": {"fans": -90}},
]}


def player(**extra):
    return {"id": "p_1", "ratings": {"Passing": 50}, **extra}


def test_fans_add_up_and_never_go_negative():
    p = player()
    cards.apply_effects(p, CARD["options"][1]["effects"])
    assert p["fans"] == 40 and p["ratings"]["Passing"] == 51
    cards.apply_effects(p, CARD["options"][2]["effects"])
    assert p["fans"] == 0


def test_deal_result_carries_the_whole_story():
    deal = {"answer": "b"}
    out = rows.deal_result(deal, CARD, "answered")
    assert out["label"] == "Do the dance" and out["text"] == "The gym loses it." and out["lesson"] == "Crowds remember fun."
    assert out["effects"]["fans"] == 40


def test_fans_round_trip_through_the_player_row():
    row = {"id": "uuid-1", "first_name": "A", "last_name": "B", "position": "PG", "height_in": 74, "weight": 180,
           "jersey": 3, "ratings": {}, "fans": 120}
    friend = rows.friend_from_row(row)
    assert friend["fans"] == 120
    friend["fans"] += 15
    friend.update(status="active", level="prep", team="ALB")
    assert rows.player_update(friend)["fans"] == 135
    rows.sync_from_row(friend, dict(row, fans=200), None)
    assert friend["fans"] == 200


if __name__ == "__main__":
    test_fans_add_up_and_never_go_negative()
    test_deal_result_carries_the_whole_story()
    test_fans_round_trip_through_the_player_row()
    print("ok test_card_outcomes")
