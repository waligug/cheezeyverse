"""Announce a freshly made player with a card: who he is, the three NBA players he plays like,
and his pixel portrait (bot/playercard.py builds the card).

New players are rows in Supabase `cv2_players`, made on the site through `cv2_create_player`, so
the engine's event feed never hears about them until a sim runs. The bot polls the table instead
and remembers which ids it has announced. On its very first poll it marks everyone already there
as seen, so switching the feature on does not flood the channel with old players.

The "shades of" names come from commissioner/archetypes.py, not a second copy of the matching:
the same 579 rated NBA players and the same style-not-level shape. Players at the same position
come first, so a point guard is never "shades of" a centre.

The creator is pinged when his Discord id can be read from Supabase auth (service key).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import playercard
from .draftq import Post
from .mapping import discord_id
from .store import Store
from .templates import TemplateBook

KEEP_IDS = 2000
LOOKBACK = timedelta(minutes=10)
FIELDS = ("id,profile_id,first_name,last_name,jersey,position,height_in,height_target,growth,weight,build,"
          "nationality,archetype,archetype2,avatar,ratings,sliders,created_at")
height = playercard.height


def comp_for(ratings, position, pool=None) -> str:
    """The NBA player this ratings sheet most plays like, at his position. "" when we cannot say."""
    best = playercard.comps(ratings, position, 1, pool)
    return best[0]["name"] if best else ""


def _when(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


class NewPlayerWatch:
    def __init__(self, supabase_url: str, supabase_key: str, store: Store, book: TemplateBook,
                 every: float = 30.0, clock=time.monotonic, fetch=None, pool=None,
                 portraits: str | Path | None = None, node: str = "node", render=None):
        self.url = (supabase_url or "").rstrip("/")
        self.key = supabase_key or ""
        self.store = store
        self.book = book
        self.every = every
        self.clock = clock
        self.fetch = fetch or self._fetch
        self.pool = pool
        self.portraits = Path(portraits) if portraits else None
        self.node = node
        self.render = render or playercard.render_portrait
        self.last: float | None = None

    def _fetch(self, path: str):
        req = urllib.request.Request(f"{self.url}{path}",
                                     headers={"apikey": self.key, "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _rows(self, since: datetime | None) -> list[dict]:
        query = f"/rest/v1/cv2_players?select={FIELDS}&order=created_at.asc"
        if since is None:
            return self.fetch(query + "&limit=1000")
        after = urllib.parse.quote((since - LOOKBACK).isoformat())
        return self.fetch(query + f"&created_at=gt.{after}&limit=100")

    def discord_for(self, profile_id) -> int | None:
        if not profile_id:
            return None
        try:
            user = self.fetch(f"/auth/v1/admin/users/{urllib.parse.quote(str(profile_id))}")
        except (OSError, ValueError, urllib.error.URLError):
            return None
        return discord_id(user) if isinstance(user, dict) else None

    def poll(self, force: bool = False) -> list[Post]:
        if not self.url or not self.key:
            return []
        if not force and self.last is not None and self.clock() - self.last < self.every:
            return []
        self.last = self.clock()
        state = self.store.section("new_players")
        since = _when(state["since"]) if state.get("since") else None
        try:
            rows = self._rows(since)
        except (OSError, ValueError, urllib.error.URLError):
            return []
        seen = state.setdefault("announced", [])
        seeding = since is None and not seen
        newest = since
        posts = []
        for row in rows if isinstance(rows, list) else []:
            pid = str(row.get("id") or "")
            if not pid or pid in seen:
                continue
            seen.append(pid)
            created = _when(row.get("created_at"))
            if created and (newest is None or created > newest):
                newest = created
            if not seeding:
                posts.append(self.announce(row))
        del seen[:-KEEP_IDS]
        state["since"] = (newest or datetime.now(timezone.utc)).isoformat()
        return posts

    def portrait(self, row: dict) -> str:
        if not self.portraits or not row.get("id"):
            return ""
        out = self.portraits / f"{row['id']}.png"
        return str(out) if self.render(row.get("avatar"), out, self.node) else ""

    def announce(self, row: dict) -> Post:
        name = f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip() or "A new player"
        matches = playercard.comps(row.get("ratings"), row.get("position"), 3, self.pool)
        names = [m["name"] for m in matches]
        did = self.discord_for(row.get("profile_id"))
        mention = f"<@{did}>" if did else ""
        if names:
            situation = "linked" if did else "unlinked"
        else:
            situation = "linked_plain" if did else "default"
        text = self.book.pick("new_player", situation, name=name, comp=names[0] if names else "",
                              comps=playercard.join_names(names), pos=row.get("position") or "",
                              height=height(row.get("height_in")), jersey=str(row.get("jersey") or ""),
                              mention=mention)
        file = self.portrait(row)
        card = playercard.build_card(row, matches, mention, rng=self.book.rng, portrait=bool(file))
        return Post("players", text, card, [did] if did else [], file)
