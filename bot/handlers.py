from __future__ import annotations

from . import views
from .config import Config
from .engine_cli import run_engine
from .links import Links
from .mapping import Mapping
from .sitedata import SiteData


class Handlers:
    def __init__(self, cfg: Config, site: SiteData, mapping: Mapping, links: Links, runner=None):
        self.cfg = cfg
        self.site = site
        self.mapping = mapping
        self.links = links
        self.runner = runner

    def is_admin(self, discord_id: int) -> bool:
        return int(discord_id) in self.cfg.admin_ids

    def resolve_league(self, arg: str | None) -> tuple[str, str] | None:
        leagues = self.site.universe().get("leagues", [])
        if not leagues:
            return None
        if not arg:
            return leagues[0]["key"], leagues[0].get("name", leagues[0]["key"])
        a = arg.lower()
        for lg in leagues:
            if a in (str(lg.get("key", "")).lower(), str(lg.get("name", "")).lower()):
                return lg["key"], lg.get("name", lg["key"])
        return None

    def league_choices(self) -> list[tuple[str, str]]:
        return [(lg.get("name", lg["key"]), lg["key"]) for lg in self.site.universe().get("leagues", []) if lg.get("key")]

    def _own_player(self, discord_id: int):
        self.mapping.ensure_fresh()
        pid = self.mapping.player_for(discord_id)
        return self.site.player(pid) if pid else None

    def _own_players(self, discord_id: int) -> list[dict]:
        self.mapping.ensure_fresh()
        found, seen = [], set()
        for pid in self.mapping.players_for(discord_id):
            player = self.site.player(pid)
            if player and player.get("id") not in seen:
                seen.add(player.get("id"))
                found.append(player)
        return found

    def me(self, discord_id: int) -> dict:
        players = self._own_players(discord_id)
        if not players:
            return views.not_found("I can not find your player. Link your Discord on the site first.")
        return views.me_embed(players[0], self.site.universe(), self.links, others=players[1:])

    def player(self, query: str) -> dict:
        direct = self.site.player(query) if query.startswith("p_") else None
        if direct is None:
            hits = self.site.find_players(query, 1)
            direct = self.site.player(hits[0]["id"]) if hits else None
        if not direct:
            return views.not_found(f"No player matching {query}.")
        return views.player_embed(direct, self.links)

    def tree(self, discord_id: int, query: str | None = None) -> dict:
        if query:
            hits = self.site.find_players(query, 1)
            player = self.site.player(hits[0]["id"]) if hits else None
        else:
            player = self._own_player(discord_id)
        if not player:
            return views.not_found("No player found for that.")
        return views.tree_embed(player, self.links)

    def _league_view(self, league: str | None, name: str, build):
        found = self.resolve_league(league)
        if not found:
            return views.not_found("I do not know that league.")
        key, label = found
        data = self.site.league(key, name)
        if not data:
            return views.not_found(f"No {name} data published yet for {label}.")
        return build(label, key, data)

    def standings(self, league: str | None = None) -> dict:
        return self._league_view(league, "standings", lambda n, k, d: views.standings_embed(n, k, d, self.links))

    def leaders(self, league: str | None = None) -> dict:
        return self._league_view(league, "leaders", lambda n, k, d: views.leaders_embed(n, k, d, self.links))

    def schedule(self, league: str | None = None, team: str = "") -> dict:
        return self._league_view(league, "schedule", lambda n, k, d: views.schedule_embed(n, k, d, self.links, team))

    def draftboard(self) -> dict:
        data = self.site.get("draft.json")
        if not data:
            return views.not_found("No draft board published yet.")
        return views.draftboard_embed(data, self.links)

    def sim(self, action: str, discord_id: int) -> dict:
        if not self.is_admin(discord_id):
            return views.not_found("Admins only.")
        kwargs = {"runner": self.runner} if self.runner else {}
        ok, out = run_engine(self.cfg, action, **kwargs)
        return views.sim_status_embed(out, ok)
