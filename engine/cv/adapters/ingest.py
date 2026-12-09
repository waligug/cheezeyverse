"""Feed to universe: what happened in the sim, filed under the friends it concerns."""
from __future__ import annotations

from ..season.constants import POTENTIAL_OF

HOT, COLD, MIN_GAMES_FOR_FORM = 1.4, 0.6, 3


def line_text(line):
    return f"{line.get('pts', 0)} pts, {line.get('reb', 0)} reb, {line.get('ast', 0)} ast"


def career_of(friend):
    return friend.setdefault("career", {"games": 0, "pts": 0, "best_pts": 0, "reb": 0, "ast": 0, "milestones": []})


def update_form(friend, lines, sim_flags):
    career = career_of(friend)
    played = [l for l in lines if l.get("min", 1) > 0]
    if career["games"] and played:
        sim_flags["career_high"] = career["best_pts"]
    form = []
    if played and career["games"] >= MIN_GAMES_FOR_FORM:
        average, mine = career["pts"] / career["games"], sum(l["pts"] for l in played) / len(played)
        form = ["hot_streak"] if mine >= HOT * average and mine >= 10 else ["slump"] if mine <= COLD * average else []
    if lines and lines[-1].get("win") is False:
        form.append("after_loss")
    return form


def book_career(friend, lines):
    career = career_of(friend)
    for line in lines:
        if line.get("min", 1) <= 0:
            continue
        career["games"] += 1
        career["pts"] += line.get("pts", 0)
        career["reb"] += line.get("reb", 0)
        career["ast"] += line.get("ast", 0)
        career["best_pts"] = max(career["best_pts"], line.get("pts", 0))
    friend["last_line"] = line_text(lines[-1]) if lines else friend.get("last_line", "")


def refresh_from_save(friend, saved):
    friend["ratings"].update(saved["ratings"])
    friend["potentials"].update({k: v for k, v in saved["potentials"].items() if k in POTENTIAL_OF.values()})
    friend["height"], friend["weight"] = saved.get("height", friend["height"]), saved.get("weight", friend["weight"])
    if friend.get("save"):
        synced = friend["save"]["synced"]
        synced["ratings"] = dict(saved["ratings"])
        synced["potentials"] = {k: saved["potentials"].get(k, v) for k, v in synced["potentials"].items()}


def ingest(uni, step, feed, results):
    friends = {p["name"]: p for p in uni["players"].values() if p.get("friend") and p["status"] == "active"}
    sim = {"games": [], "top": {}, "flags": {}, "boxes": {}, "ctx": {}, "standings": {}, "awards": [], "news": [],
           "champion": {}, "playoff_wins": {}, "weekly": [], "notable": []}
    for league in step.leagues:
        here = {n: (p["slot"]["dob"] if p.get("save") and p["save"]["league"] == league else None)
                for n, p in friends.items() if p["level"] == league}
        data = feed.read(league, results[league], uni, {n: d for n, d in here.items() if d})
        sim["games"] += [dict(g, league=league) for g in data["games"]]
        sim["standings"][league] = data["standings"]
        for tid, row in data["standings"].items():
            uni["teams"][tid].update(wins=row["w"], losses=row["l"], streak=row.get("streak", ""))
        uni["last_day"][league] = max(uni["last_day"].get(league, 0), data["last_day"])
        everyone = [(l["pts"], n, l) for n, ls in data["box"].items() for l in ls if l.get("min", 1) > 0]
        sim["top"][league] = [{"name": n, "team": l["team"], "pts": l["pts"], "line": line_text(l)}
                              for _, n, l in sorted(everyone, key=lambda t: -t[0])[:3]]
        sim["notable"] += [dict(l, name=n, league=league) for _, n, l in sorted(everyone, key=lambda t: -t[0])
                           if l["pts"] >= 30 or sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if l.get(k, 0) >= 10) >= 3][:10]
        sim["awards"] += data["awards"]
        sim["news"] += data["news"]
        sim["weekly"] += data["weekly"]
        if data["champion"]:
            sim["champion"][league] = data["champion"]
        sim["playoff_wins"].update(data["playoff_wins"])
        for name, friend in friends.items():
            if friend["level"] != league:
                continue
            lines = data["box"].get(name, [])
            flags = sim["flags"].setdefault(friend["id"], {})
            sim["ctx"][friend["id"]] = update_form(friend, lines, flags)
            sim["boxes"][friend["id"]] = lines
            book_career(friend, lines)
            if name in data["ratings"]:
                refresh_from_save(friend, data["ratings"][name])
            if name in data["depth"]:
                friend["depth"] = data["depth"][name]
                friend["role"] = friend["depth"]["role"]
        for award in data["weekly"]:
            key = f"{award['award']}:{award['date']}:{award['name']}"
            if award["name"] in friends and key not in uni["awards_seen"] and "week" in award["award"].lower():
                uni["awards_seen"].append(key)
                sim["flags"].setdefault(friends[award["name"]]["id"], {})["player_of_week"] = True
    return sim
