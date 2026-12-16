"""A run that died after writing its events does not write the same ids again on resume; the bot skips ids it has seen."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from cv.adapters import outbound  # noqa: E402
from cv.runner.notify import EventLog  # noqa: E402


class Hub:
    def __init__(self, events, uni):
        self.events, self.uni = events, uni


def batch():
    return [{"id": f"s9:{n}", "type": "recap", "payload": {"n": n}} for n in range(4)]


def test_a_resumed_flush_does_not_repeat_event_ids():
    with tempfile.TemporaryDirectory() as tmp:
        log = EventLog(Path(tmp) / "events.jsonl")
        outbound.flush_events(Hub(log, {"events": batch()}))
        outbound.flush_events(Hub(log, {"events": batch()}))  # died before the save: events_done was lost
        ids = [e["id"] for e in log.read()]
        assert ids == [f"s9:{n}" for n in range(4)], ids


def test_the_bot_skips_an_id_it_already_handled():
    from bot.events import EventFeed

    class Store(dict):
        def set(self, k, v):
            self[k] = v
    with tempfile.TemporaryDirectory() as tmp:
        log = EventLog(Path(tmp) / "events.jsonl")
        for e in batch() + batch()[:2]:
            log.emit(e["type"], e["id"], **e["payload"])
        feed = EventFeed(tmp, Store())
        first = feed.new_events()
        assert [e["id"] for e in first] == [f"s9:{n}" for n in range(4)]
        for e in first:
            feed.mark(e)
        assert feed.new_events() == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
