import csv
import re
from pathlib import Path


def load_team_csv(path, league_key):
    """Rows of universe/teams.csv for one league as team dicts (id is the abbreviation)."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return [{"id": r["abbrev"], "city": r["city"], "nickname": r["nickname"], "abbrev": r["abbrev"],
                 "color": r["color"], "division": int(r["division"]), "arena": r["arena"], "state": r.get("state", "")}
                for r in csv.DictReader(handle) if r["league"] == league_key]


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


class TeamDirectory:
    """Maps the names FBPB3 prints (city or nickname) and roster-link numbers to team dicts. Teams not in the
    directory get a made-up abbreviation so a bare HTML folder still exports."""

    def __init__(self, teams=None):
        self.known = list(teams or [])
        self.by_name = {}
        for team in self.known:
            for name in (team["city"], team["nickname"], f'{team["city"]} {team["nickname"]}'):
                self.by_name[_norm(name)] = team
        self.by_ref = {}
        self.synthetic = {}

    def learn_ref(self, ref, name):
        if ref:
            self.by_ref[ref] = self.resolve(name)

    def resolve(self, name, ref=""):
        if ref in self.by_ref:
            return self.by_ref[ref]
        team = self.by_name.get(_norm(name))
        if team is None:
            team = self.synthetic.get(_norm(name)) or self._invent(name)
        return team

    def _invent(self, name):
        taken = {t["id"] for t in self.known} | {t["id"] for t in self.synthetic.values()}
        letters = re.sub(r"[^A-Z]", "", name.upper()) or "TEAM"
        abbrev = letters[:3].ljust(3, "X")
        n = 1
        while abbrev in taken:
            n += 1
            abbrev = f"{letters[:2]}{n}"
        team = {"id": abbrev, "city": name, "nickname": "", "abbrev": abbrev, "color": "", "division": 0, "arena": ""}
        self.synthetic[_norm(name)] = team
        return team

    def all_teams(self):
        return self.known + list(self.synthetic.values())
