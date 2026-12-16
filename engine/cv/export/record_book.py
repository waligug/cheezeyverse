"""The record book: every player's season totals and single-game bests, per league, kept across v2 seasons in
the engine state dir. records.json is built from it."""
import json
import os
from pathlib import Path

from ..season.traits import played
from .build_gamelog import player_totals
from .build_league import game_id
from .qualify import season_length, season_over, team_games

BOOK_FILE = "record_book.json"
HIGH_KEYS = ("pts", "reb", "ast", "stl", "blk", "tpm")


def ident(player):
    return str(player.get("uni") or f'{player["fbpb_id"]}|{player["name"]}')


class RecordBook:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path and self.path.exists() else {}
        self.players = data.get("players", {})
        self.leagues = data.get("leagues", {})
        self._saved = self._dump()

    def _dump(self):
        return json.dumps({"version": 1, "leagues": self.leagues, "players": self.players}, sort_keys=True,
                          separators=(",", ":"))

    def save(self):
        text = self._dump()
        if not self.path or text == self._saved:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.path)
        self._saved = text
        return True

    def season_info(self, league, season):
        return self.leagues.get(league, {}).get(str(season))

    def entries(self, league):
        prefix = league + "|"
        return [(key[len(prefix):], e) for key, e in self.players.items() if key.startswith(prefix)]

    def _entry(self, league, who, name, fbpb_id):
        entry = self.players.setdefault(f"{league}|{who}", {"name": name, "seasons": {}, "highs": {}})
        entry.update(name=name, fbpb_id=str(fbpb_id))
        return entry

    def update(self, ctx):
        season = str(ctx.season)
        self.leagues.setdefault(ctx.key, {})[season] = {
            "length": season_length(ctx.source), "played": team_games(ctx.source), "final": season_over(ctx.source)}
        by_seat = {}
        for fbpb_id, (player, _, team) in ctx.players.items():
            entry = self._entry(ctx.key, ident(player), player["name"], fbpb_id)
            entry["friend"] = ctx.is_friend(fbpb_id)
            if player.get("uni"):
                entry["uni"] = player["uni"]
            by_seat[str(fbpb_id)] = entry
            stats = player["season"]
            if stats.get("gp"):
                entry["seasons"][season] = {"gp": stats["gp"], "team": team["id"], **player_totals(player)}
        self._highs(ctx, int(season), by_seat)

    def _highs(self, ctx, season, by_seat):
        for game in ctx.source.games:
            box = ctx.source.boxes.get(game["box"]) if game["played"] and game["phase"] == "regular" else None
            sides = (box or {}).get("teams", [])[:2]
            for n, side in enumerate(sides):
                opp = sides[1 - n]["name"] if len(sides) == 2 else ""
                for p in side["players"]:
                    if not played(p) or not p.get("fbpb_id"):
                        continue
                    entry = by_seat.get(str(p["fbpb_id"])) or self._entry(
                        ctx.key, f'{p["fbpb_id"]}|{p["name"]}', p["name"], p["fbpb_id"])
                    for key in HIGH_KEYS:
                        value, best = p.get(key) or 0, entry["highs"].get(key)
                        if value > 0 and (best is None or value > best["v"]):
                            entry["highs"][key] = {"v": value, "season": season, "day": game["day"],
                                                   "game": game_id(ctx, game), "opp": ctx.team_id(opp) if opp else ""}
