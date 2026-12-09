import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.config import Config  # noqa: E402

SITE = "https://cheese.example"


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def make_web_data() -> Path:
    root = Path(tempfile.mkdtemp())
    team = {"id": "t1", "name": "Wheel City", "abbr": "WHL", "color": "#2255cc"}
    write(root / "universe.json", {"season": 1, "day": 3, "next_sim_at": "2026-12-10T19:00:00",
          "leagues": [{"key": "pro", "name": "Pro", "teams": [team]}, {"key": "college", "name": "College", "teams": []}]})
    write(root / "players/index.json", [
        {"id": "p_aaaa1111", "name": "Cheddar Jones", "team": "Wheel City", "level": "pro"},
        {"id": "p_bbbb2222", "name": "Gouda Smith", "team": "Wheel City", "level": "pro"}])
    write(root / "players/p_aaaa1111.json", {
        "id": "p_aaaa1111", "name": "Cheddar Jones", "team": team, "level": "pro", "position": "SG",
        "avatar": "img/avatars/p_aaaa1111.png", "ratings": {"JumpShot": 71, "3pShot": 66, "Handling": 60},
        "season": {"gp": 3, "pts": 21.3, "reb": 4.0, "ast": 5.1}, "career": {"gp": 40, "pts": 18.2},
        "awards": [{"name": "Player of the Week"}],
        "path_history": [{"level": "prep", "path": "shooter", "specialty": "sniper"}]})
    write(root / "leagues/pro/standings.json", {"teams": [
        {"id": "t1", "name": "Wheel City", "w": 2, "l": 1}, {"id": "t2", "name": "Brie Town", "w": 3, "l": 0, "streak": "W3"}]})
    write(root / "leagues/pro/leaders.json", {"categories": [
        {"key": "pts", "name": "Points", "rows": [{"name": "Cheddar Jones", "team": "Wheel City", "value": 21.3}]}]})
    write(root / "leagues/pro/schedule.json", {"games": [
        {"id": "g1", "day": 3, "home": "Wheel City", "away": "Brie Town", "home_score": 101, "away_score": 99, "played": True},
        {"id": "g2", "day": 4, "home": "Brie Town", "away": "Wheel City"}]})
    write(root / "draft.json", {"board": [{"rank": 1, "name": "Gouda Smith", "pos": "PG", "from": "Rind High"}]})
    return root


def make_config(**overrides) -> Config:
    base = dict(site_url=SITE, admin_ids=frozenset({1}), channel_daily=10, channel_draft=11,
                channel_milestones=12, channel_ops=13, commissioner_id=99,
                templates_dir=tempfile.mkdtemp(), draft_pick_seconds=20.0)
    base.update(overrides)
    return Config(**base)
