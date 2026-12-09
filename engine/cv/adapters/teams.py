from ..config import REPO
from ..export.teamdir import TeamDirectory, load_team_csv


def team_rows(repo=REPO):
    return {key: load_team_csv(repo / "universe" / "teams.csv", key) for key in ("prep", "college", "pro")}


def team_number(rows, league, team_id):
    ids = [t["id"] for t in rows[league]]
    return ids.index(team_id) + 1


def directory(rows, league):
    return TeamDirectory(rows[league])
