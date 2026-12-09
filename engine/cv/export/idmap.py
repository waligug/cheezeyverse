import hashlib
import json
import os
from pathlib import Path


class IdMap:
    """Stable `p_<8 hex>` ids. Keyed by league + FBPB3 id + name, saved as JSON in the engine state dir.
    A promotion carries the old id to the new league key with `carry`."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.entries = {}
        if self.path and self.path.exists():
            self.entries = json.loads(self.path.read_text(encoding="utf-8")).get("entries", {})
        self._used = set(self.entries.values())
        self.dirty = False

    @staticmethod
    def key(league, fbpb_id, name):
        return f"{league}|{fbpb_id}|{name}"

    def get(self, league, fbpb_id, name):
        key = self.key(league, fbpb_id, name)
        if key not in self.entries:
            self.entries[key] = self._fresh(key)
            self.dirty = True
        return self.entries[key]

    def lookup(self, league, fbpb_id, name):
        return self.entries.get(self.key(league, fbpb_id, name))

    def carry(self, old_league, old_fbpb_id, old_name, new_league, new_fbpb_id, new_name=None):
        pid = self.lookup(old_league, old_fbpb_id, old_name)
        if pid is None:
            return None
        self.entries[self.key(new_league, new_fbpb_id, new_name or old_name)] = pid
        self.dirty = True
        return pid

    def _fresh(self, key):
        salt = 0
        while True:
            pid = "p_" + hashlib.sha1(f"{key}#{salt}".encode("utf-8")).hexdigest()[:8]
            if pid not in self._used:
                self._used.add(pid)
                return pid
            salt += 1

    def save(self):
        if not self.path or not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"entries": dict(sorted(self.entries.items()))}, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
        self.dirty = False
