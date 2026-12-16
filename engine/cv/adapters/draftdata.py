"""draft.json for the site: the big board, combine, signing day and results, from the universe."""
from __future__ import annotations

from ..season.progression import ProgressionConfig
from ..season.util import rng_for
from .phases import board_for


def combine_row(p, entry, seed):
    rng = rng_for(seed, "combine", entry["name"])
    height = entry.get("height") or p.get("height") or 76
    ratings = p.get("ratings") or {}
    jump, quick, strength = ratings.get("Jumping", 50), ratings.get("Quickness", 50), ratings.get("Strength", 50)
    return {"rank": entry["rank"], "player_id": entry["player_id"], "name": entry["name"], "height": height,
            "wingspan": height + rng.randint(0, 4), "vertical": round(18 + jump * 0.22 + rng.random() * 2),
            "sprint": round(3.9 - quick * 0.011 + rng.random() * 0.1, 2),
            "lane_agility": round(13.2 - quick * 0.018 + rng.random() * 0.15, 2), "bench": round(strength / 6 + rng.randint(0, 3))}


def projection(players, level):
    # Supply defaults on copies only. A player without ratings cannot be ranked.
    eligible = {}
    for pid, p in players.items():
        if not p or p.get("level") != level or p.get("status") != "active" or not p.get("name") or not p.get("ratings"):
            continue
        eligible[pid] = dict(p, id=p.get("id") or pid, age=p.get("age") or (17 if level == "prep" else 21),
                             class_year=p.get("class_year") or 0,
                             potentials=p.get("potentials") or {}, friend=p.get("friend", False),
                             team=p.get("team"), pos=p.get("pos"))
    return board_for({"players": eligible}, ProgressionConfig(), level)


def board_rows(board, players):
    keys = ("rank", "player_id", "name", "pos", "height", "from", "grade", "note")
    rows = []
    for b in board or []:
        if not b or not b.get("name"):
            continue
        row = {k: b.get(k) for k in keys}
        row["rank"] = row["rank"] or len(rows) + 1
        if row["player_id"]:
            row["avatar"] = (players.get(row["player_id"]) or {}).get("avatar")
        rows.append(row)
    return rows


def signing_rows(uni, state):
    out = []
    for pid in state.get("signing") or []:
        p = (uni.get("players") or {}).get(pid)
        if not p or not p.get("name"):
            continue
        old = next((h for h in reversed(p.get("history") or []) if h and h.get("to") == "college"), {})
        out.append({"name": p["name"], "pos": p.get("pos"), "from": (uni.get("schools") or {}).get(pid),
                    "to": old.get("team") or (p.get("team") if p.get("level") == "college" else None),
                    "player_id": pid if p.get("friend") else None, "avatar": p.get("avatar")})
    return out


def result_rows(players, state):
    picks = [p for p in state.get("picks") or [] if p and p.get("round") and p.get("pick") and p.get("team")]
    per_round = max((p["pick"] for p in picks), default=0)
    rows = []
    for pick in picks:
        p = players.get(pick.get("player"))
        if not p or not p.get("name"):
            continue
        rows.append({"round": pick["round"], "pick": pick["pick"], "overall": (pick["round"] - 1) * per_round + pick["pick"],
                     "team": pick["team"], "name": p["name"], "pos": p.get("pos"),
                     "from": (state.get("schools") or {}).get(pick.get("player")),
                     "player_id": pick.get("player") if p.get("friend") else None, "avatar": p.get("avatar")})
    return rows


def build_draft(uni, seed="cv"):
    players = uni.get("players") or {}
    states = {int(k): v for k, v in (uni.get("draft_state") or {}).items() if str(k).isdigit() and v}
    year = (uni.get("calendar") or {}).get("season")
    season = int(year) if str(year).isdigit() else max(states, default=None)
    current = states.get(season, {})
    locked = current.get("board") or {}
    final = current.get("status") == "done"
    college = locked.get("college")
    status = "done" if final else "open" if college is not None else "projected"
    if status == "projected":
        college = projection(players, "college")
    board = board_rows(college, players)
    projected_signers = []
    if not final:
        prep = locked.get("prep")
        projected_signers = board_rows(prep if prep is not None else projection(players, "prep"), players)

    finished = max((s for s, st in states.items() if st.get("status") == "done"), default=None)
    signed = max((s for s, st in states.items() if st.get("status") == "done" and st.get("signing")), default=None)
    signing = signing_rows(uni, states.get(signed, {}))
    results = result_rows(players, states.get(finished, {}))
    # Saved CPU board entries have no public id. Never resolve a friend's ratings by name.
    cpu = {p["name"]: p for p in players.values() if p and p.get("name") and not p.get("friend")}
    combine = [combine_row((players.get(b["player_id"]) if b["player_id"] else cpu.get(b["name"])) or {}, b, seed)
               for b in board[:30]]
    return {"season": season, "status": status, "big_board": board, "combine": combine,
            "signing_day": signing, "signing_season": signed, "signing_projection": projected_signers,
            "results": results, "results_season": finished}
