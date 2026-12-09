"""Site data: the FBPB3 export (cv.export) plus what only the engine knows."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..codec import LeagueDat, snapshot
from ..export import IdMap, export_site, load_league_folder
from ..export.writer import read_json, write_json
from .draftdata import build_draft
from .hub import get_hub
from .teams import team_rows
from ..season.roles import depth_info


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
        draft = build_draft(uni, self.hub.seed)
        if draft:
            write_json(out / "draft.json", draft)
        copy_rules(self.config.repo, out)
        return []

    def _site(self, sources, out, uni):
        state = self.config.data_dir
        friends = self._friends(sources, uni, state)
        codec = {}
        for source in sources:
            path = self.config.save_dir(source.key) / "league.dat"
            if path.exists():
                codec[source.key] = snapshot(LeagueDat.open(path))
        export_site(sources, out, state, teams={s.key: self.rows[s.key] for s in sources}, friends=friends, codec=codec,
                    next_sim_at=uni["db"].get("next_sim_at"))
        self._depth(sources, out, state)

    def _friends(self, sources, uni, state):
        by_name = {p["name"]: p for p in uni["players"].values() if p.get("friend")}
        idmap = IdMap(Path(state) / "player_ids.json")
        found = {}
        for source in sources:
            for roster in source.rosters.values():
                for p in roster["players"]:
                    friend = by_name.get(p["name"])
                    if friend:
                        found[f"{source.key}:{p['fbpb_id']}"] = {"avatar": friend.get("avatar") or None, "bio": None}
                        idmap.entries[idmap.key(source.key, p["fbpb_id"], p["name"])] = friend["id"]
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
                        write_json(path, data)


def copy_rules(repo, out):
    pairs = [(repo / "game", out / "game"), (repo / "content", out / "content")]
    for src, dst in pairs:
        for path in sorted(src.rglob("*.json")):
            target = dst / path.relative_to(src)
            if not target.exists() or target.read_bytes() != path.read_bytes():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
