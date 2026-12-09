import os
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ENGINE.parent))

from cv.codec import LeagueDat  # noqa: E402


def compare(path):
    from commissioner.codec.league_dat import LeagueDat as V1
    old, new = V1(path), LeagueDat.open(path)
    problems = []
    if len(old.players) != len(new.players):
        problems.append(f"player count v1={len(old.players)} v2={len(new.players)}")
    for a, b in zip(old.players, new.players):
        mine = (b.S, b.E, b.R, b.T1, b.id, b.name, b.values, b.contract)
        theirs = (a.S, a.E, a.R, a.T1, a.id, a.name, a.values, a.contract)
        if mine != theirs:
            problems.append(f"player {a.name} (id {a.id}) differs")
    old_teams, new_teams = old.teams(), new.teams()
    if old_teams != new_teams:
        problems.append("teams() differ")
    if old.season_day() != new.season_day():
        problems.append(f"season_day v1={old.season_day()} v2={new.season_day()}")
    if getattr(old, "depth_score", None) != new.depth_score:
        problems.append(f"depth score v1={getattr(old, 'depth_score', None)} v2={new.depth_score}")
    inferred = [p.name for p in new.players if p.id_source == "inferred"]
    return problems, len(new.players), len(new_teams), inferred


def main():
    path = os.environ.get("CV_TEST_SAVE")
    if not path:
        print("skipped: set CV_TEST_SAVE to a real league.dat to compare v2 against v1")
        return 0
    problems, players, teams, inferred = compare(path)
    print(f"{players} players, {teams} teams, {len(inferred)} ids inferred (signing refused for them)")
    for line in problems:
        print("MISMATCH", line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
