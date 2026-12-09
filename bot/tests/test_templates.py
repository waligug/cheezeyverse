import json
import random
import tempfile
from pathlib import Path

import _common as c
from bot.store import Store
from bot.templates import TemplateBook


def book(pools=None, seed=1):
    tmp = Path(tempfile.mkdtemp())
    if pools is not None:
        (tmp / "draft_pick.json").write_text(json.dumps(pools))
    store = Store(tmp / "s.json")
    return TemplateBook(tmp, store, random.Random(seed)), store, tmp


def test_no_repeat_within_recent_window():
    lines = [f"line {i} {{name}}" for i in range(14)]
    b, store, _ = book({"default": lines})
    picks = [b.pick("draft_pick", "default", name="X") for _ in range(60)]
    assert len(set(picks[:10])) == 10
    for i in range(10, len(picks)):
        assert picks[i] not in picks[i - 10:i]


def test_recent_persists_across_instances():
    pools = {"default": [f"l{i} {{name}}" for i in range(12)]}
    b, store, tmp = book(pools)
    first = [b.pick("draft_pick", "default", name="X") for _ in range(10)]
    store.save()
    b2 = TemplateBook(tmp, Store(tmp / "s.json"), random.Random(99))
    assert b2.pick("draft_pick", "default", name="X") not in first


def test_missing_placeholder_values_skip_template():
    b, _, _ = book({"default": ["{name} from {school}", "{name} goes"]})
    for _ in range(5):
        assert b.pick("draft_pick", "default", name="Ana", school="") == "Ana goes"


def test_fallbacks():
    b, _, _ = book(None)
    assert "Ana" in b.pick("draft_pick", "friend", name="Ana", pick=3, team="T")
    assert "Ana" in b.pick("ping", "card_dealt", name="Ana")
    assert b.pick("nonexistent_file", "x", name="Ana") == "Ana"


def test_grouped_and_missing_situation_uses_default():
    b, _, _ = book({"default": ["d {name}"], "friend": ["f {name}"]})
    assert b.pick("draft_pick", "friend", name="A") == "f A"
    assert b.pick("draft_pick", "first_overall", name="A") == "d A"


def test_real_content_situations():
    real = Path(__file__).resolve().parents[2] / "content" / "templates"
    store = Store(Path(tempfile.mkdtemp()) / "s.json")
    b = TemplateBook(real, store, random.Random(3))
    got = b.pick("draft_pick", "first_overall", name="Ana", team="Wheel City", school="Brie U", pick="1", pos="PG", round="1")
    assert "Ana" in got or "Wheel City" in got
    assert b.pick("ping", "card_waiting", name="Ana") != "Ana"
    assert "{" not in b.pick("recap", "blowout_win", team="A", opp="B", score="90-50", name="Ana")
    assert "{" not in b.pick("milestone", "career_high", name="Ana", value="40", stat="points", prev="30", opp="B")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
