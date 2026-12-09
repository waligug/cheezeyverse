"""Copy every Cheezeyverse table out of Supabase into JSON files (service role, read-only).

    python tools/db_dump.py D:/Cheezeyverse-backups/db-2039-end
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commissioner import store                                         # noqa: E402

TABLES = ["profiles", "characters", "upgrade_requests", "point_ledger", "rating_snapshots",
          "settings", "tree_nodes"]
PAGE = 1000


def dump(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for t in TABLES:
        rows, start = [], 0
        while True:
            batch = store._table(t, {"select": "*", "offset": str(start), "limit": str(PAGE)})
            rows += batch
            if len(batch) < PAGE:
                break
            start += PAGE
        (out / f"{t}.json").write_text(json.dumps(rows, indent=1, default=str), encoding="utf-8")
        counts[t] = len(rows)
    (out / "_counts.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    return counts


if __name__ == "__main__":
    print(dump(sys.argv[1]))
