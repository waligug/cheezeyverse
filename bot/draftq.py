from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

from .store import Store


@dataclass
class Post:
    channel: str
    content: str = ""
    embed: dict | None = None
    mention_ids: list[int] = field(default_factory=list)
    file: str = ""  # a PNG to attach as portrait.png (the embed points at attachment://portrait.png)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Post":
        return cls(**data)


class DraftQueue:
    def __init__(self, store: Store, interval: float, clock=time.monotonic):
        self.store = store
        self.interval = interval
        self.clock = clock
        self.next_at = 0.0

    def _items(self) -> list[dict]:
        return self.store.data.setdefault("draft_queue", [])

    def __len__(self) -> int:
        return len(self._items())

    def push(self, post: Post) -> None:
        self._items().append(post.to_dict())

    def pop_due(self) -> Post | None:
        items = self._items()
        now = self.clock()
        if not items or now < self.next_at:
            return None
        self.next_at = now + self.interval
        return Post.from_dict(items.pop(0))

    def wait_seconds(self) -> float:
        return max(0.0, self.next_at - self.clock()) if self._items() else 0.0
