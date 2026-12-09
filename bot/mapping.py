from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

REFRESH_SECONDS = 600


class Mapping:
    def __init__(self, supabase_url="", supabase_key="", fallback_file="", clock=time.monotonic, fetch=None):
        self.url = supabase_url
        self.key = supabase_key
        self.fallback = Path(fallback_file) if fallback_file else None
        self.clock = clock
        self.fetch = fetch or self._fetch
        self.loaded_at: float | None = None
        self.by_discord: dict[int, str] = {}
        self.by_player: dict[str, int] = {}

    def _fetch(self, table: str, query: str) -> list[dict]:
        req = urllib.request.Request(
            f"{self.url}/rest/v1/{table}?{query}",
            headers={"apikey": self.key, "Authorization": f"Bearer {self.key}"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _from_supabase(self) -> list[tuple[int, str]]:
        profiles = self.fetch("cv2_profiles", "select=id,discord_id&discord_id=not.is.null")
        players = self.fetch("cv2_players", "select=id,profile_id&active=eq.true")
        discord_by_profile = {p["id"]: int(p["discord_id"]) for p in profiles if p.get("discord_id")}
        return [(discord_by_profile[p["profile_id"]], p["id"]) for p in players if p.get("profile_id") in discord_by_profile]

    def _from_file(self) -> list[tuple[int, str]]:
        rows = json.loads(self.fallback.read_text(encoding="utf-8"))
        if isinstance(rows, dict):
            return [(int(d), p) for d, p in rows.items()]
        return [(int(r["discord_id"]), r["player_id"]) for r in rows]

    def refresh(self) -> bool:
        pairs = None
        if self.url and self.key:
            try:
                pairs = self._from_supabase()
            except (OSError, ValueError, KeyError, urllib.error.URLError):
                pairs = None
        if pairs is None and self.fallback:
            try:
                pairs = self._from_file()
            except (OSError, ValueError, KeyError):
                pairs = None
        if pairs is None:
            return False
        self.by_discord = {d: p for d, p in pairs}
        self.by_player = {p: d for d, p in pairs}
        self.loaded_at = self.clock()
        return True

    def ensure_fresh(self) -> None:
        if self.loaded_at is None or self.clock() - self.loaded_at > REFRESH_SECONDS:
            if not self.refresh():
                self.loaded_at = self.clock() - REFRESH_SECONDS + 30

    def player_for(self, discord_id: int) -> str | None:
        return self.by_discord.get(int(discord_id))

    def discord_for(self, player_id: str) -> int | None:
        return self.by_player.get(player_id)

    def mention(self, player_id: str) -> str:
        d = self.discord_for(player_id)
        return f"<@{d}>" if d else ""
