"""Turns what a sim left behind (HTML Output, league.dat) into plain dicts. Players are keyed by their FBPB3 id."""
from __future__ import annotations

from pathlib import Path

from ..codec import LeagueDat, POTENTIALS, RATINGS
from ..export.source import load_league_folder
from ..season import stories
from ..season.roles import depth_info
from .teams import directory, team_rows

EMPTY = {"games": [], "box": {}, "box_ids": {}, "standings": {}, "ratings": {}, "awards": [], "weekly": [], "news": [],
         "depth_ids": {}, "champion": None, "playoff_wins": {}, "last_day": 0, "highlights": [], "audit": []}


def empty():
    return {k: (v.copy() if hasattr(v, "copy") else v) for k, v in EMPTY.items()}


def last_day(uni, league):
    """The last game day already read for this league, this season. Days start over every season."""
    same = uni.get("last_day_season", {}).get(league) == uni["calendar"]["season"]
    return uni.get("last_day", {}).get(league, 0) if same else 0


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
        since = last_day(uni, league)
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
                    line = dict({k: v for k, v in p.items() if k not in ("fbpb_id", "name", "pos")},
                                team=own, opp=opp, win=won, day=game["day"], fid=str(p.get("fbpb_id") or ""))
                    data["box"].setdefault(p["name"], []).append(line)
                    if p.get("fbpb_id"):
                        data["box_ids"].setdefault(str(p["fbpb_id"]), []).append(line)
        self._rosters(data, source, tid)
        data["audit"] = list(source.audit)
        for h in source.highlights:
            if h["day"] > since and h.get("team_name"):
                data["highlights"].append(dict(h, team=tid(h["team_name"], h["team_ref"]),
                                               opp=tid(h["opp_name"], h["opp_ref"]) if h.get("opp_name") else ""))
        data["awards"] = [{"award": a["award"], "name": a["name"], "fid": str(a.get("fbpb_id") or ""), "group": a["group"],
                           "league": league} for a in source.season_awards if a["group"] != "staff"]
        data["weekly"] = [{"award": w["award"], "name": r["name"], "fid": str(r.get("fbpb_id") or ""),
                           "date": r["date"].isoformat()} for w in source.weekly_awards for r in w["rows"]]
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
                info = depth_info(s.get("gs", 0), s.get("gp", 0), games, s.get("mpg", 0.0), rank)
                data["depth_ids"][str(p["fbpb_id"])] = dict(info, team=team)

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
        for pid, who in friends.items():
            player = lg.by_id.get(int(who["fid"])) if str(who.get("fid", "")).isdigit() else None
            if player is None or player.name != who["name"]:
                continue
            v = player.values
            out[pid] = {"ratings": {k: v[k] for k in RATINGS if k not in ("3pUsage", "Fouling")},
                        "tendencies": {k: v[k] for k in ("3pUsage", "Fouling")},
                        "potentials": {k: v[k] for k in POTENTIALS}, "height": v["Height"], "weight": v["Weight"]}
        return out
