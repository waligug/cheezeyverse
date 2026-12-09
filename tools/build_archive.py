"""Freeze the published site as a permanent, self-contained archive under site/archive/<version>/.

The copy keeps every page (league sites included) and swaps the live database for a JSON file:
its js/supabase.js imports tools/archive/archive-db.js instead of supabase-js, and
data/archive-db.json holds the public rows the pages read - characters (public columns only,
with their owner's display name and rating snapshots embedded), settings and tree nodes. Point
ledgers and upgrade requests are owner-only on the live site and are NOT published.

site/archive/ is gitignored on master; publish.git_push() force-adds site/, so the archive rides
along on every deploy from then on.

    python tools/build_archive.py v1 "Cheezeyverse v1 · 2026-2059 · archived"
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commissioner import store                                         # noqa: E402

SITE = ROOT / "site"
PUBLIC_CHARACTER = [
    "id", "owner", "first_name", "last_name", "position", "height_inches", "archetype",
    "league", "team_abbrev", "status", "game_dob", "ratings", "potentials",
    "points_available", "points_spent", "created_at", "jersey_preference", "hometown", "build",
    "weight_lbs", "career_goal", "traits", "quiz_answers", "growth_bias", "height_seed",
    "expected_adult_height", "college_years", "declared", "level_history", "league_player_ids",
    "draft_round", "draft_pick", "draft_season", "retired_season", "retired_reason", "nodes",
    "cap_breakers",
]


def _all(table, select="*"):
    rows, start = [], 0
    while True:
        batch = store._table(table, {"select": select, "offset": str(start), "limit": "1000"})
        rows += batch
        if len(batch) < 1000:
            return rows
        start += 1000


def data():
    names = {p["id"]: p.get("display_name") for p in _all("profiles", "id,display_name")}
    snaps = {}
    for s in _all("rating_snapshots"):
        snaps.setdefault(s["character_id"], []).append(
            {k: s.get(k) for k in ("season", "week", "ratings", "potentials", "height_inches",
                                   "league", "taken_at")})
    chars = []
    for c in _all("characters", ",".join(PUBLIC_CHARACTER)):
        c["owner_profile"] = {"display_name": names.get(c.get("owner"))}
        c["rating_snapshots"] = snaps.get(c["id"], [])
        chars.append(c)
    return {
        "characters": chars,
        "profiles": [{"id": k, "display_name": v} for k, v in names.items()],
        "settings": _all("settings", "key,value"),
        "tree_nodes": _all("tree_nodes"),
        "rating_snapshots": [dict(s, character_id=cid) for cid, rows in snaps.items() for s in rows],
    }


def build(version, label, out=None):
    dest = Path(out) if out else SITE / "archive" / version
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(SITE, dest, ignore=lambda d, names: ["archive"] if Path(d) == SITE else [])

    sb = dest / "js" / "supabase.js"
    text = sb.read_text(encoding="utf-8")
    text, n = re.subn(r"^import \{ createClient \} from '[^']+';$",
                      "import { createClient } from './archive-db.js';", text, flags=re.M)
    if n != 1:
        raise SystemExit("could not find the supabase-js import in js/supabase.js")
    sb.write_text(text, encoding="utf-8")
    shutil.copy(ROOT / "tools" / "archive" / "archive-db.js", dest / "js" / "archive-db.js")

    cfg = dest / "config.js"
    ctext = cfg.read_text(encoding="utf-8")
    ctext = ctext.replace("universeName: 'The Cheezeyverse',",
                          f"universeName: 'The Cheezeyverse ({version})',\n  archiveLabel: {json.dumps(label)},", 1)
    cfg.write_text(ctext, encoding="utf-8")

    (dest / "data").mkdir(exist_ok=True)
    payload = data()
    (dest / "data" / "archive-db.json").write_text(json.dumps(payload, default=str), encoding="utf-8")
    files = sum(1 for _ in dest.rglob("*") if _.is_file())
    print(f"archive {version}: {files} files, {len(payload['characters'])} characters -> {dest}")
    return dest


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "v1",
          sys.argv[2] if len(sys.argv) > 2 else "Archive - read-only",
          sys.argv[3] if len(sys.argv) > 3 else None)
