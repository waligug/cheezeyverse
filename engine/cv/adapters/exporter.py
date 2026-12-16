"""Site data: the FBPB3 export (cv.export) plus what only the engine knows."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..codec import LeagueDat, snapshot
from ..export import IdMap, export_site, load_league_folder
from ..export.writer import read_json, write_json
from .draftdata import build_draft
from .hub import get_hub
from .teams import directory, team_rows
from ..export.build_players import RATING_KEYS, blank_row, index_entry, seed_page, unset_depth
from ..export.context import LEAGUE_NAMES
from ..season import summer, traits, trust
from ..season.roles import depth_info
from ..season.util import identity


class SiteExporter:
    def __init__(self, config):
        self.config = config
        self.hub = get_hub(config)
        self.rows = team_rows(config.repo)

    def export(self, step, results, out_dir):
        out = Path(out_dir)
        uni = self.hub.uni
        sources = [load_league_folder(r.html_dir, key, uni["calendar"]["season"])
                   for key, r in results.items() if r.html_dir and Path(r.html_dir).exists()]
        if sources:
            self._site(sources, out, uni)
        else:
            write_json(out / "universe.json", self._universe(uni, out))
            self._friend_pages(out, uni)
        draft = build_draft(uni, self.hub.seed)
        if draft:
            write_json(out / "draft.json", draft)
        copy_rules(self.config.repo, out)
        return []

    def _site(self, sources, out, uni):
        state = self.config.data_dir
        friends = self._friends(sources, uni, state)
        add_rating_seeds(friends, out, self.config.backups_dir, {s.key: self.config.save_dir(s.key).name for s in sources})
        codec = {}
        for source in sources:
            path = self.config.save_dir(source.key) / "league.dat"
            if path.exists():
                codec[source.key] = snapshot(LeagueDat.open(path))
            elif (path.parent / "world.json").exists():
                from ..zengm import source as zsource, world as zworld
                codec[source.key] = zsource.snapshot(zworld.load(path.parent))
        export_site(sources, out, state, teams={s.key: self.rows[s.key] for s in sources}, friends=friends, codec=codec,
                    next_sim_at=uni["db"].get("next_sim_at"))
        self._depth(sources, out, state)

    def _universe(self, uni, out):
        old = read_json(out / "universe.json") or {}
        leagues = {l["key"]: l for l in old.get("leagues", [])}
        for league in self.config.leagues:
            leagues.setdefault(league.key, {"key": league.key, "name": LEAGUE_NAMES.get(league.key, league.key),
                                            "teams": self.rows.get(league.key, [])})
        return {"season": uni["calendar"]["season"], "day": max(uni.get("last_day", {}).values(), default=old.get("day", 0)),
                "phase": uni["calendar"].get("phase", old.get("phase")), "next_sim_at": uni["db"].get("next_sim_at"),
                "leagues": [leagues[l.key] for l in self.config.leagues if l.key in leagues]}

    def _friends(self, sources, uni, state):
        mine = {identity(p): p for p in uni["players"].values() if p.get("friend") and identity(p)}
        idmap = IdMap(Path(state) / "player_ids.json")
        found = {}
        for source in sources:
            teams = directory(self.rows, source.key)
            for ref, roster in source.rosters.items():
                tid = teams.resolve(roster["team_name"], ref)["id"]
                for p in roster["players"]:
                    friend = mine.get((source.key, str(p["fbpb_id"])))
                    if friend and friend["save"]["team"] == tid:
                        found[f"{source.key}:{p['fbpb_id']}"] = {"avatar": friend.get("avatar") or None, "bio": None,
                                                                 "id": friend["id"]}
                        idmap.entries[idmap.key(source.key, p["fbpb_id"], p["name"])] = friend["id"]
                        idmap.dirty = True
        carry_by_universe(idmap, sources)
        idmap._used = set(idmap.entries.values())
        idmap.save()
        return found

    def _depth(self, sources, out, state):
        idmap = IdMap(Path(state) / "player_ids.json")
        for source in sources:
            for ref, roster in source.rosters.items():
                games = roster["w"] + roster["l"]
                ranked = sorted(roster["players"], key=lambda p: -p["season"].get("mpg", 0))
                for rank, p in enumerate(ranked, 1):
                    pid = idmap.lookup(source.key, p["fbpb_id"], p["name"])
                    path = out / "players" / f"{pid}.json"
                    data = read_json(path) if pid else None
                    if data:
                        s = p["season"]
                        data["depth"] = depth_info(s.get("gs", 0), s.get("gp", 0), games, s.get("mpg", 0.0), rank)
                        friend = self.hub.uni["players"].get(pid) or {}
                        data["recent_games"] = (friend.get("depth") or {}).get("recent_games", data.get("recent_games", []))
                        if friend.get("friend"):
                            self._settled(data, friend)
                        write_json(path, data)

    def _settled(self, data, friend):
        """What only the engine knows about a friend: settled ratings, coach, cards, Summer and traits."""
        if isinstance(friend.get("ratings"), dict) and data.get("ratings_kind", "numbers") == "numbers":
            data["ratings"] = {k: friend["ratings"][k] for k in RATING_KEYS if k in friend["ratings"]}
        if "trust" in friend:
            data["coach"] = dict(trust.public(friend), name=trust.coach_name(self.hub.seed, friend.get("team")))
        if isinstance(friend.get("card_room"), dict):
            data["card_room"] = friend["card_room"]
        if friend.get("summer"):
            data["summer"] = friend["summer"]
        data["summer_band"], data["summer_age"] = summer.band_of(friend), friend.get("age")  # what the engine will use
        if "tally" in friend:
            data["traits"] = traits.public(friend)

    def _friend_pages(self, out, uni):
        """No box sources (the offseason): each friend's page still gets what the engine settled, keyed by his id.
        The finished season's rows and games stay on the page as history. A friend seated since the last export gets
        a first page from his record. A new season or team has no role or minutes rank yet."""
        season, index_path = uni["calendar"]["season"], out / "players" / "index.json"
        index = (read_json(index_path) or {}).get("players", [])
        for friend in uni["players"].values():
            if not friend.get("friend") or not friend.get("id"):
                continue
            path = out / "players" / f'{friend["id"]}.json'
            data = read_json(path) or (seed_page(friend, season) if friend.get("status") == "active" else None)
            if not data:
                continue
            fresh = (data.get("current") or {}).get("season") != season or data.get("team") != friend.get("team")
            data["level"], data["team"] = friend.get("level") or data["level"], friend.get("team")
            data["age"] = friend.get("age", data.get("age"))
            if fresh:
                data["current"] = blank_row(season, data["level"], data["team"])
                data["depth"] = unset_depth(season, data["team"])
            self._settled(data, friend)
            write_json(path, data)
            entry = index_entry(data)
            at = next((n for n, e in enumerate(index) if e.get("id") == entry["id"]), len(index))
            index[at:at + 1] = [entry]
        write_json(index_path, {"players": index})


def carry_by_universe(idmap, sources):
    """ZenGM rosters name each player's universe id: one site page per person, whichever league he is in now."""
    for source in sources:
        for roster in source.rosters.values():
            for p in roster["players"]:
                if not p.get("uni"):
                    continue
                key, ukey = idmap.key(source.key, p["fbpb_id"], p["name"]), f"uni|{p['uni']}"
                pid = idmap.entries.get(ukey) or idmap.get(source.key, p["fbpb_id"], p["name"])
                if idmap.entries.get(key) != pid or idmap.entries.get(ukey) != pid:
                    idmap.entries[key] = idmap.entries[ukey] = pid
                    idmap.dirty = True


def add_rating_seeds(friends, out, backups_dir, folders):
    """A friend page with fewer than two rating points gets one per sim from the run backups (each holds the
    world as it stood before that sim)."""
    wanted = {}
    for key, info in friends.items():
        page = read_json(Path(out) / "players" / f'{info["id"]}.json') or {}
        if len(page.get("rating_history") or []) < 2:
            league, sid = key.split(":", 1)
            wanted.setdefault(league, {})[sid] = info
    for league, seats in wanted.items():
        for path in sorted(Path(backups_dir).glob(f"*/{folders.get(league, '-')}/world.json")):
            world = read_json(path) or {}
            for sid, info in seats.items():
                p = world.get("players", {}).get(sid)
                if p and p.get("uni") == info["id"] and p.get("ratings"):
                    info.setdefault("rating_seed", []).append({
                        "season": world["season"], "day": world["day"], "level": league, "height": p.get("height"),
                        "weight": p.get("weight"), "ratings": {k: p["ratings"][k] for k in RATING_KEYS if k in p["ratings"]}})


def copy_rules(repo, out):
    pairs = [(repo / "game", out / "game"), (repo / "content", out / "content")]
    for src, dst in pairs:
        for path in sorted(src.rglob("*.json")):
            target = dst / path.relative_to(src)
            if not target.exists() or target.read_bytes() != path.read_bytes():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
