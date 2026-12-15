import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards, training  # noqa: E402


def test_mood_scales_training():
    assert training.mood_mult({"morale": 50}) == 1.0
    assert training.mood_mult({"morale": 90}) > 1.0 > training.mood_mult({"morale": 10})
    assert 0.75 <= training.mood_mult({"morale": -500}) and training.mood_mult({"morale": 500}) <= 1.25


def test_mood_drifts_home():
    p = {"morale": 58}
    training.drift_mood(p, 3)
    assert p["morale"] == 55
    p = {"morale": 49}
    training.drift_mood(p, 5)
    assert p["morale"] == 50


def test_card_tendency_survives_rebuild():
    p = {"id": "x", "ratings": {}, "tendencies": {"3pUsage": 40}, "base_tendencies": {"3pUsage": 40}}
    cards.apply_effects(p, {"tendencies": {"3pUsage": 5}})
    assert p["base_tendencies"]["3pUsage"] == 45 and p["tendencies"]["3pUsage"] == 45


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("mood tests ok")
