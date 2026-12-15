from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

REFRESH_SECONDS = 600


def discord_id(user: dict) -> int | None:
    for ident in user.get("identities") or []:
        if ident.get("provider") == "discord":
            raw = (ident.get("identity_data") or {}).get("provider_id") or (ident.get("identity_data") or {}).get("sub") or ident.get("provider_id") or ident.get("id")
            if str(raw or "").isdigit():
                return int(raw)
    meta = user.get("user_metadata") or {}
    raw = meta.get("provider_id") or meta.get("sub")
    return int(raw) if str(raw or "").isdigit() else None


class Mapping:
    def __init__(self, supabase_url="", supabase_key="", fallback_file="", clock=time.monotonic, fetch=None, fetch_users=None):
        self.url = supabase_url
        self.key = supabase_key
        self.fallback = Path(fallback_file) if fallback_file else None
        self.clock = clock
        self.fetch = fetch or self._fetch
        self.fetch_users = fetch_users or self._fetch_users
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

    def _fetch_users(self) -> list[dict]:
        users, page = [], 1
        while True:
            req = urllib.request.Request(
                f"{self.url}/auth/v1/admin/users?page={page}&per_page=200",
                headers={"apikey": self.key, "Authorization": f"Bearer {self.key}"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                batch = json.loads(resp.read().decode("utf-8")).get("users", [])
            users += batch
            if len(batch) < 200:
                return users
            page += 1

    def _from_supabase(self) -> list[tuple[int, str]]:
        discord_by_user = {u["id"]: d for u in self.fetch_users() if (d := discord_id(u))}
        players = self.fetch("cv2_players", "select=id,profile_id,public_id&status=in.(pending,active)")
        pairs = []
        for p in players:
            d = discord_by_user.get(p.get("profile_id"))
            if d:
                pairs += [(d, pid) for pid in (p.get("public_id"), p["id"]) if pid]
        return pairs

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
        self.by_discord = {}
        self.all_by_discord = {}
        for d, p in pairs:
            self.by_discord.setdefault(d, p)
            if p not in self.all_by_discord.setdefault(d, []):
                self.all_by_discord[d].append(p)
        self.by_player = {p: d for d, p in pairs}
        self.loaded_at = self.clock()
        return True

    def ensure_fresh(self) -> None:
        if self.loaded_at is None or self.clock() - self.loaded_at > REFRESH_SECONDS:
            if not self.refresh():
                self.loaded_at = self.clock() - REFRESH_SECONDS + 30

    def player_for(self, discord_id: int) -> str | None:
        return self.by_discord.get(int(discord_id))

    def players_for(self, discord_id: int) -> list[str]:
        found = getattr(self, "all_by_discord", {}).get(int(discord_id))
        if found:
            return list(found)
        one = self.player_for(discord_id)
        return [one] if one else []

    def discord_for(self, player_id: str) -> int | None:
        return self.by_player.get(player_id)

    def mention(self, player_id: str) -> str:
        d = self.discord_for(player_id)
        return f"<@{d}>" if d else ""
