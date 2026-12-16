from __future__ import annotations

import json
from pathlib import Path

from .store import Store

EVENT_TYPES = frozenset({
    "sim_started", "sim_finished", "sim_failed", "recap", "milestone", "card_dealt",
    "challenge_result", "signing_day_start", "signing", "draft_start", "draft_pick",
    "draft_end", "award", "highlight", "audit",
    "move_request", "transfer_offers", "transfer", "trade", "move_denied", "fan_milestone", "brand_deal_signed",
    "trait_earned",
})
KEEP_IDS = 5000


class EventFeed:
    def __init__(self, directory: str | Path, store: Store):
        self.directory = Path(directory) if directory else None
        self.store = store

    def _all(self) -> list[dict]:
        if not self.directory or not self.directory.is_dir():
            return []
        events = []
        for path in sorted(self.directory.glob("*.jsonl")):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("id") is not None and event.get("type"):
                    events.append(event)
        return events

    def seen(self) -> list[str]:
        return self.store.get("seen_event_ids", [])

    def new_events(self) -> list[dict]:
        seen = set(self.seen())
        out, ids = [], set()
        for event in self._all():
            eid = str(event["id"])
            if eid in seen or eid in ids:
                continue
            ids.add(eid)
            out.append(event)
        return out

    def mark(self, event: dict) -> None:
        ids = self.seen()
        ids.append(str(event["id"]))
        self.store.set("seen_event_ids", ids[-KEEP_IDS:])
        self.store.set("last_event_id", str(event["id"]))
