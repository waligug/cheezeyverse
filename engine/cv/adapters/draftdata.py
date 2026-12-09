"""draft.json for the site: the big board, combine, signing day and results, from the universe."""
from __future__ import annotations

from ..season.util import rng_for


def combine_row(uni, entry, seed):
    p = uni["players"].get(entry["_pid"], {})
    rng = rng_for(seed, "combine", entry["name"])
    height = entry.get("height") or p.get("height") or 76
    ratings = p.get("ratings", {})
    jump, quick, strength = ratings.get("Jumping", 50), ratings.get("Quickness", 50), ratings.get("Strength", 50)
    return {"rank": entry["rank"], "player_id": entry["player_id"], "name": entry["name"], "height": height,
            "wingspan": height + rng.randint(0, 4), "vertical": round(18 + jump * 0.22 + rng.random() * 2),
            "sprint": round(3.9 - quick * 0.011 + rng.random() * 0.1, 2),
            "lane_agility": round(13.2 - quick * 0.018 + rng.random() * 0.15, 2), "bench": round(strength / 6 + rng.randint(0, 3))}


def board_rows(board):
    return [{k: b[k] for k in ("rank", "player_id", "name", "pos", "height", "from", "grade", "note")} for b in board]


def signing_rows(uni, state):
    out = []
    for pid in state.get("signing", []):
        p = uni["players"][pid]
        old = next((h for h in reversed(p["history"]) if h.get("to") == "college"), {})
        out.append({"name": p["name"], "pos": p["pos"], "from": uni.get("schools", {}).get(pid), "to": old.get("team", p["team"]),
                    "player_id": pid if p["friend"] else None})
    return out


def result_rows(uni, state):
    per_round = max((p["pick"] for p in state.get("picks", [])), default=0)
    rows = []
    for pick in state.get("picks", []):
        p = uni["players"][pick["player"]]
        rows.append({"round": pick["round"], "pick": pick["pick"], "overall": (pick["round"] - 1) * per_round + pick["pick"],
                     "team": pick["team"], "name": p["name"], "pos": p["pos"], "from": state.get("schools", {}).get(pick["player"]),
                     "player_id": pick["player"] if p["friend"] else None})
    return rows


def build_draft(uni, seed="cv"):
    states = uni.get("draft_state") or {}
    if not states:
        return None
    open_season = max(states)
    finished = [s for s, st in states.items() if st.get("status") == "done"]
    latest = states[open_season]
    done = states[max(finished)] if finished else {}
    board = [dict(b, _pid=b["player_id"] or "") for b in latest.get("board", {}).get("college", [])]
    for b in board:
        match = next((p for p in uni["players"].values() if p["name"] == b["name"]), None)
        b["_pid"] = match["id"] if match else ""
    return {"season": int(open_season), "status": latest.get("status", "open"),
            "big_board": board_rows(latest.get("board", {}).get("college", [])) +
            [dict(r, rank=r["rank"] + len(board)) for r in board_rows(latest.get("board", {}).get("prep", []))],
            "combine": [combine_row(uni, b, seed) for b in board[:30]],
            "signing_day": signing_rows(uni, done), "results": result_rows(uni, done),
            "results_season": int(max(finished)) if finished else None}
