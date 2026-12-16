"""Review 2, finding 6: a choice card can be answered until the sim that settles it starts, and that sim settles it.
No sim may show a card the database already refuses."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards  # noqa: E402

CARD = {"id": "cc_900", "safe_option": "a", "options": [{"id": "a", "effects": {}}, {"id": "b", "effects": {"points": 2}}]}


def deal(deadline=4, answer=None):
    out = {"key": "s1:p1:cc_900", "player_id": "p1", "card_id": "cc_900", "sim_id": "s1", "deadline_sim_no": deadline,
           "status": "open", "safe": "a", "answer": None}
    if answer:
        out["pending_answer"] = answer
    return out


def players():
    return {"p1": {"id": "p1", "ratings": {}, "sliders": {}}}


def test_unanswered_card_settles_at_its_deadline_sim():
    d = deal()
    cards.settle([d], {"cc_900": CARD}, players(), 3, "s3")
    assert d["status"] == "open", "sim 3 is before the deadline: still answerable"
    cards.settle([d], {"cc_900": CARD}, players(), 4, "s4")
    assert d["status"] == "expired" and d["answer"] == "a" and d["resolved_sim_no"] == 4, d


def test_answer_frozen_at_the_deadline_sim_counts():
    d = deal(answer="b")
    cards.settle([d], {"cc_900": CARD}, players(), 4, "s4")
    assert d["status"] == "answered" and d["answer"] == "b" and d["points_entries"][0]["amount"] == 2, d


def test_old_deal_past_its_deadline_still_settles():
    d = deal(deadline=2)
    cards.settle([d], {"cc_900": CARD}, players(), 5, "s5")
    assert d["status"] == "expired", d


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_windows")
