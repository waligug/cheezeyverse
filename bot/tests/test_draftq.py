import tempfile
from pathlib import Path

import _common as c
from bot.draftq import DraftQueue, Post
from bot.store import Store


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def test_pacing():
    clock = Clock()
    store = Store(Path(tempfile.mkdtemp()) / "s.json")
    q = DraftQueue(store, 20, clock)
    for i in range(3):
        q.push(Post("draft", f"pick {i}"))
    assert q.pop_due().content == "pick 0"
    assert q.pop_due() is None
    clock.t += 19.9
    assert q.pop_due() is None
    assert 0 < q.wait_seconds() < 0.2
    clock.t += 0.2
    assert q.pop_due().content == "pick 1"
    clock.t += 100
    assert q.pop_due().content == "pick 2"
    assert q.pop_due() is None and len(q) == 0


def test_queue_survives_restart():
    clock = Clock()
    path = Path(tempfile.mkdtemp()) / "s.json"
    store = Store(path)
    q = DraftQueue(store, 20, clock)
    q.push(Post("draft", "a", {"title": "t"}, [5]))
    q.push(Post("draft", "b"))
    store.save()
    q2 = DraftQueue(Store(path), 20, clock)
    first = q2.pop_due()
    assert first.content == "a" and first.embed == {"title": "t"} and first.mention_ids == [5]
    assert len(q2) == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
