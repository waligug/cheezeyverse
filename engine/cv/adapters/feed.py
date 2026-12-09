"""Turns what a sim left behind (HTML Output, league.dat) into the plain dicts the season code uses.
A feed has one method, read(); tests plug in a synthetic one."""
from __future__ import annotations

from pathlib import Path

from ..codec import LeagueDat
from ..export.source import load_league_folder
from ..season import stories
from ..season.roles import depth_info
from .teams import directory, team_rows

EMPTY = {"games": [], "box": {}, "standings": {}, "ratings": {}, "awards": [], "weekly": [], "news": [],
         "depth": {}, "champion": None, "playoff_wins": {}, "last_day": 0}


def empty():
    return {k: (v.copy() if hasattr(v, "copy") else v) for k, v in EMPTY.items()}


class HtmlFeed:
    def __init__(self, config):
        self.config = config
        self.rows = team_rows(config.repo)

    def read(self, league, result, uni, friends):
        data = empty()
        if result.html_dir and Path(result.html_dir).exists():
            self._from_html(data, league, result, uni)
        data["ratings"] = self._from_save(league, friends)
        return data

    def _from_html(self, data, league, result, uni):
        source = load_league_folder(result.html_dir, league, uni["calendar"]["season"])
        teams = directory(self.rows, league)
        since = uni.get("last_day", {}).get(league, 0)
        tid = lambda name, ref="": teams.resolve(name, ref)["id"]
        for row in source.standings:
            data["standings"][tid(row["team_name"], row["team_ref"])] = {
                "w": row["w"], "l": row["l"], "streak": row["streak"]}
        data["last_day"] = max((g["day"] for g in source.games if g["played"]), default=since)
        for game in source.games:
            if not game["played"] or game["day"] <= since or game["phase"] == "allstar":
                continue
            home, away = tid(game["home"]), tid(game["away"])
            data["games"].append({"id": f"g_{league}_{game['day']}_{game['slot']}", "day": game["day"], "home": home,
                                  "away": away, "home_score": game["home_score"], "away_score": game["away_score"],
                                  "phase": game["phase"]})
            box = source.boxes.get(game["box"]) or {"teams": []}
            for side in box["teams"][:2]:
                own = tid(side["name"])
                opp = away if own == home else home
                won = (game["home_score"] > game["away_score"]) == (own == home)
                for p in side["players"]:
                    data["box"].setdefault(p["name"], []).append(
                        dict({k: v for k, v in p.items() if k not in ("fbpb_id", "name", "pos")},
                             team=own, opp=opp, win=won))
        self._rosters(data, source, tid)
        data["awards"] = [{"award": a["award"], "name": a["name"], "group": a["group"], "league": league}
                          for a in source.season_awards if a["group"] != "staff"]
        data["weekly"] = [{"award": w["award"], "name": r["name"], "date": r["date"].isoformat()}
                          for w in source.weekly_awards for r in w["rows"]]
        if source.champions and source.champions[0]["season"] == uni["calendar"]["season"]:
            data["champion"] = tid(source.champions[0]["champion"]["team_name"])
        data["news"] = self._news(source, tid, teams)
        for rnd in source.playoffs.get("rounds", []):
            for series in rnd["series"]:
                for side in ("a", "b"):
                    team = tid(series[side]["team_name"], series[side]["team_ref"])
                    data["playoff_wins"][team] = data["playoff_wins"].get(team, 0) + series[side]["wins"]

    def _rosters(self, data, source, tid):
        for ref, roster in source.rosters.items():
            team = tid(roster["team_name"], ref)
            games = roster["w"] + roster["l"]
            ranked = sorted(roster["players"], key=lambda p: -p["season"].get("mpg", 0))
            for rank, p in enumerate(ranked, 1):
                s = p["season"]
                data["depth"][p["name"]] = depth_info(s.get("gs", 0), s.get("gp", 0), games, s.get("mpg", 0.0), rank)
                data["depth"][p["name"]]["team"] = team

    def _news(self, source, tid, teams):
        items = []
        for ref, roster in sorted(source.rosters.items()):
            team = teams.resolve(roster["team_name"], ref)
            for row in roster.get("unavailable", []):
                weeks = next((int(t) for t in row if t.isdigit()), None)
                if len(row) >= 2 and weeks:
                    items.append({"kind": "injury", "ref": f"{ref}:{row[0]}", "values": {
                        "name": row[0], "team": stories.full_name(team), "injury": row[1], "weeks": weeks}})
        return items

    def _from_save(self, league, friends):
        path = self.config.save_dir(league) / "league.dat"
        if not friends or not path.exists():
            return {}
        lg = LeagueDat.open(path)
        out = {}
        for name, dob in friends.items():
            hits = [p for p in lg.players if p.name == name and (not dob or p.dob == dob)]
            if len(hits) == 1:
                v = hits[0].values
                from ..codec import POTENTIALS, RATINGS
                out[name] = {"ratings": {k: v[k] for k in RATINGS if k not in ("3pUsage", "Fouling")},
                             "tendencies": {k: v[k] for k in ("3pUsage", "Fouling")},
                             "potentials": {k: v[k] for k in POTENTIALS}, "height": v["Height"], "weight": v["Weight"]}
        return out
