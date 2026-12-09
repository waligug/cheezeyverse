from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

CACHE_SECONDS = 60


class SiteData:
    def __init__(self, local_dir: str = "", site_url: str = "", clock=time.monotonic):
        self.local_dir = Path(local_dir) if local_dir else None
        self.base_url = f"{site_url}/data" if site_url else ""
        self.clock = clock
        self._cache: dict[str, tuple[float, dict | list | None]] = {}

    def get(self, path: str):
        hit = self._cache.get(path)
        if hit and self.clock() - hit[0] < CACHE_SECONDS:
            return hit[1]
        value = self._load(path)
        self._cache[path] = (self.clock(), value)
        return value

    def _load(self, path: str):
        if self.local_dir:
            try:
                return json.loads((self.local_dir / path).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
        if self.base_url:
            try:
                with urllib.request.urlopen(f"{self.base_url}/{path}", timeout=10) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except (OSError, ValueError, urllib.error.URLError):
                return None
        return None

    def universe(self):
        return self.get("universe.json") or {}

    def player(self, player_id: str):
        return self.get(f"players/{player_id}.json")

    def player_index(self) -> list[dict]:
        data = self.get("players/index.json") or []
        return data.get("players", []) if isinstance(data, dict) else data

    def find_players(self, query: str, limit: int = 25) -> list[dict]:
        q = query.strip().lower()
        rows = self.player_index()
        hits = [r for r in rows if q and q in str(r.get("name", "")).lower()]
        return (hits or [r for r in rows if not q])[:limit]

    def league(self, key: str, name: str):
        return self.get(f"leagues/{key}/{name}.json")

    def league_keys(self) -> list[str]:
        return [lg.get("key") for lg in self.universe().get("leagues", []) if lg.get("key")]
