import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .htmltables import read_page
from .parse_awards import (parse_champions, parse_playoffs, parse_season_awards, parse_weekly_awards)
from .parse_box import parse_box
from .parse_roster import parse_roster
from .parse_schedule import assign_days, parse_schedule
from .parse_standings import parse_standings
from .parse_stats import parse_leaders, parse_team_leaders
from .parse_transactions import parse_transactions


@dataclass
class LeagueSource:
    key: str
    title: str = ""
    page_date: str = ""
    standings: list = field(default_factory=list)
    playoff_standings: list = field(default_factory=list)
    games: list = field(default_factory=list)
    leaders: list = field(default_factory=list)
    team_leaders: list = field(default_factory=list)
    rosters: dict = field(default_factory=dict)
    season_awards: list = field(default_factory=list)
    weekly_awards: list = field(default_factory=list)
    champions: list = field(default_factory=list)
    playoffs: dict = field(default_factory=dict)
    transactions: list = field(default_factory=list)
    boxes: dict = field(default_factory=dict)
    season: int = 0
    highlights: list = field(default_factory=list)
    audit: list = field(default_factory=list)


def _read(folder, name):
    path = folder / name
    return read_page(path) if path.exists() else None


def _league_title(folder):
    page = _read(folder, "index.htm")
    return page.title if page else ""


def _page_date(folder):
    standings = folder / "standings.htm"
    match = re.search(r"Page created: ([A-Za-z]+ \d+, \d{4})", standings.read_text(encoding="latin-1")) \
        if standings.exists() else None
    return match.group(1) if match else ""


def guess_season(source):
    if source.playoffs.get("season"):
        return source.playoffs["season"]
    played = [g["date"] for g in source.games if g["phase"] == "regular"]
    if played:
        return min(played).year
    return source.champions[0]["season"] + 1 if source.champions else 0


def mark_exhibitions(source):
    # the schedule also lists the All-Star game (West vs East, 2030-02-10 in the fixture), which is nobody's record
    known = {r["team_name"] for r in source.standings}
    for game in source.games:
        if known and (game["home"] not in known or game["away"] not in known):
            game["phase"] = "allstar"


def _from_json(path, key, season):
    data = json.loads(path.read_text(encoding="utf-8"))
    for game in data["games"]:
        game["date"] = date.fromisoformat(game["date"])
    for weekly in data["weekly_awards"]:
        for row in weekly["rows"]:
            row["date"] = date.fromisoformat(row["date"])
    for row in data["transactions"]:
        row["date"] = date.fromisoformat(row["date"])
    source = LeagueSource(**{k: v for k, v in data.items() if k in LeagueSource.__dataclass_fields__})
    source.key, source.season = key, season or source.season
    return source


def load_league_folder(folder, key, season=None):
    """Parse an FBPB3 HTML Output folder (or the source.json a ZenGM sim leaves). Missing pages stay empty."""
    folder = Path(folder)
    if (folder / "source.json").exists():
        return _from_json(folder / "source.json", key, season)
    source = LeagueSource(key=key, title=_league_title(folder), page_date=_page_date(folder))
    loaders = (("standings.htm", "standings", parse_standings), ("playoffstandings.htm", "playoff_standings", parse_standings),
               ("leaders.htm", "leaders", parse_leaders), ("teamleaders.htm", "team_leaders", parse_team_leaders),
               ("seasonawards.htm", "season_awards", parse_season_awards), ("awards.htm", "weekly_awards", parse_weekly_awards),
               ("champs.htm", "champions", parse_champions), ("playoffs.htm", "playoffs", parse_playoffs),
               ("transactions.htm", "transactions", parse_transactions))
    for name, attribute, parser in loaders:
        page = _read(folder, name)
        if page:
            setattr(source, attribute, parser(page))
    schedule = _read(folder, "schedule.htm")
    if schedule:
        source.games = assign_days(parse_schedule(schedule))
        mark_exhibitions(source)
    for path in sorted((folder / "rosters").glob("roster*.htm")) if (folder / "rosters").exists() else []:
        source.rosters[re.sub(r"\D", "", path.stem)] = parse_roster(read_page(path))
    for game in source.games:
        box_path = folder / "boxes" / f"box{game['box']}.htm"
        if game["box"] and box_path.exists():
            source.boxes[game["box"]] = parse_box(read_page(box_path))
    source.season = season or guess_season(source)
    return source
