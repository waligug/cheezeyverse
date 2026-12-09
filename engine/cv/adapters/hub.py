"""One shared bundle per run: the engine state, the gateway to the user-facing tables, the content and
the event log. The season, store and exporter adapters are loaded separately by the runner; they find
each other here so they never hold two copies of the universe."""
from __future__ import annotations

import os
from pathlib import Path

from ..runner.notify import EventLog
from ..store import HttpRest, JsonStore, MemoryGateway, RestGateway, SupabaseStore
from .content import load_content
from .feed import HtmlFeed

_HUBS: dict = {}


class NotConfigured(RuntimeError):
    pass


class Hub:
    def __init__(self, config, kv=None, gateway=None, content=None, feed=None, clock=None):
        self.config = config
        self.kv = kv or self._default_kv()
        self.gateway = gateway or self._default_gateway()
        self.content = content or load_content(config.repo)
        self.feed = feed or HtmlFeed(config)
        self.events = EventLog(config.events_path)
        self.clock = clock
        self._uni = None
        self.pulled = False
        self.seed = "cv"

    def _default_kv(self):
        if os.environ.get("CV_SUPABASE_URL") and os.environ.get("CV_SUPABASE_SERVICE_KEY"):
            return SupabaseStore()
        return JsonStore(self.config.data_dir / "store")

    def _default_gateway(self):
        if os.environ.get("CV_SUPABASE_URL") and os.environ.get("CV_SUPABASE_SERVICE_KEY"):
            return RestGateway(HttpRest())
        raise NotConfigured("set CV_SUPABASE_URL and CV_SUPABASE_SERVICE_KEY (the engine reads and writes the cv2_* tables)")

    @property
    def uni(self):
        if self._uni is None:
            self._uni = self.kv.get("state", "uni")
            if self._uni is None:
                from .bootstrap import new_universe
                self._uni = new_universe(self.config)
                self.save()
        return self._uni

    def save(self, holder=None):
        self.kv.put("state", "uni", self.uni if holder is None else holder)

    def now(self):
        from datetime import datetime, timezone
        return self.clock() if self.clock else datetime.now(timezone.utc)


def get_hub(config, **parts) -> Hub:
    key = str(config.data_dir)
    if key not in _HUBS:
        _HUBS[key] = Hub(config, **parts)
    return _HUBS[key]


def install_hub(config, hub):
    _HUBS[str(config.data_dir)] = hub
    return hub


def reset_hubs():
    _HUBS.clear()
