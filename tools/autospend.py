"""Spend every active character's banked points the way a dedicated owner would.

FOR THE FAST-FORWARD. Nobody logs in for twenty simulated years, so without this the points
just bank and the characters ride the game's own progression. This files ordinary
upgrade_requests through the service role - the database's own guard prices each one, caps it
at the ceiling and refuses anything over budget - so it cannot buy anything a person could not.

BY BUILD. A character's build is what he is already best at: his top FOCUS ratings out of the
archetype shape (commissioner/archetypes.SHAPE), read from his ratings each time it runs. Each
step buys +1 on the LOWEST of those, so the build fills in evenly instead of one rating racing to
its ceiling. A rating at its ceiling gets its ceiling raised first; a rating that cannot go
higher at all drops out. It stops at the first refusal for money.

    python tools/autospend.py --dry-run     # prints the plan, files nothing
    python tools/autospend.py               # files the requests (approved when auto_approve is on)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commissioner import store                                         # noqa: E402
from commissioner.archetypes import SHAPE as _SHAPE                     # noqa: E402

# 3pUsage is a shot TENDENCY, not a skill - buying it only makes him shoot more threes.
SHAPE = [k for k in _SHAPE if k != "3pUsage"]

FOCUS = 6
MAX_STEPS = 400          # per character per run - a runaway guard, never reached in practice


def focus_ratings(ratings, n=FOCUS):
    vals = {k: int((ratings or {}).get(k) or 0) for k in SHAPE}
    return sorted(vals, key=lambda k: (-vals[k], SHAPE.index(k)))[:n]


def _file(character_id, rating, kind):
    rows = store._request("POST", "/rest/v1/upgrade_requests",
                          body={"character_id": character_id, "rating": rating, "delta": 1,
                                "kind": kind, "note": "autospend"},
                          prefer="return=representation")
    return rows[0] if isinstance(rows, list) and rows else rows


def spend_one(c, dry_run=False, log=print):
    name = f'{c["first_name"]} {c["last_name"]}'
    ratings = {k: int(v) for k, v in (c.get("ratings") or {}).items() if str(v).lstrip("-").isdigit()}
    focus = focus_ratings(ratings)
    eff = {k: ratings.get(k, 0) for k in focus}
    dead, bought, spent, ids = set(), {}, 0, []
    if dry_run:
        log(f"{name}: {c.get('points_available')} pts, build {', '.join(focus)}")
        return {"name": name, "spent": 0, "ids": []}
    for _ in range(MAX_STEPS):
        live = [k for k in focus if k not in dead]
        if not live:
            break
        k = min(live, key=lambda r: (eff[r], focus.index(r)))
        try:
            row = _file(c["id"], k, "rating")
        except store.StoreError as exc:
            msg = str(exc)
            if "capped at" in msg:
                try:
                    row = _file(c["id"], k, "potential")
                    spent += int(row.get("cost") or 0)
                    ids.append(row["id"])
                    bought[k + " ceiling"] = bought.get(k + " ceiling", 0) + 1
                    continue
                except store.StoreError as exc2:
                    if "unspent" in str(exc2):
                        break
                    dead.add(k)
                    continue
            if "unspent" in msg:
                break
            log(f"{name}: {k} refused - {msg[-160:]}")
            dead.add(k)
            continue
        spent += int(row.get("cost") or 0)
        ids.append(row["id"])
        eff[k] += 1
        bought[k] = bought.get(k, 0) + 1
    if bought:
        log(f"{name}: spent {spent} - " + ", ".join(f"{k} +{v}" for k, v in bought.items()))
    return {"name": name, "spent": spent, "ids": ids}


def run(dry_run=False, log=print):
    chars = [c for c in store.characters() if (c.get("status") or "") not in ("retired", "pending")
             and c.get("league")]
    out = [spend_one(c, dry_run=dry_run, log=log) for c in chars]
    ids = [i for r in out for i in r["ids"]]
    if ids and not bool((store.get_settings() or {}).get("auto_approve", False)):
        store.approve_requests(ids)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    run(dry_run=a.dry_run)


if __name__ == "__main__":
    main()
