"""Stories out of a recorded sim: the recap, milestones and news. Situations come from the game data
(who won by how much, who put up a triple-double) and the wording from content/templates."""
from __future__ import annotations

from ..season import stories
from ..season.postsim import emit
from ..season.util import rng_for
from .ingest import line_text
from .phases import team_card

CAREER_TOTALS = (500, 1000, 2500, 5000, 10000)
LEAGUE_NAMES = {"prep": "Prep League", "college": "College League", "pro": "Pro League"}


def build_events(uni, hub, step, plan, sim):
    templates = hub.content["templates"]
    friends = {p["name"]: p for p in uni["players"].values() if p.get("friend") and p["status"] == "active"}
    if plan.phase in ("regular", "playoffs") and sim["games"]:
        recap(uni, hub, step, plan, sim, friends, templates)
    milestones(uni, step, sim)
    news(uni, hub, step, sim, templates)


def recap(uni, hub, step, plan, sim, friends, templates):
    teams = uni["teams"]
    box = {}
    for line in sim["notable"]:
        box.setdefault(line["name"], []).append(line)
    for pid, lines in sim["boxes"].items():
        box[uni["players"][pid]["name"]] = lines
    standings = {tid: row for league in sim["standings"].values() for tid, row in league.items()}
    situation, headline, values = stories.recap_headline(templates, sim["games"], teams, box, set(friends), standings,
                                                         hub.seed, step.key)
    rng = rng_for(hub.seed, "blurb", step.key)
    played = [(p, sim["boxes"][p["id"]]) for p in friends.values() if sim["boxes"].get(p["id"])]
    friend_rows = []
    for p, lines in played:
        row = {"player_id": p["id"], "name": p["name"], "team": team_card(uni, p["team"]), "line": line_text(lines[-1])}
        blurb = stories.friend_blurb(templates, situation, dict(values, name=p["name"], pts=lines[-1]["pts"],
                                                                reb=lines[-1]["reb"], ast=lines[-1]["ast"]), rng)
        friend_rows.append(dict(row, blurb=blurb) if blurb else row)
    leagues = [{"key": key, "name": LEAGUE_NAMES.get(key, key), "top": [
        {"player_id": next((p["id"] for p in uni["players"].values() if p["name"] == t["name"]), None), "name": t["name"],
         "team": team_card(uni, t["team"]), "line": t["line"]} for t in tops]} for key, tops in sim["top"].items()]
    day = max(uni["last_day"].values(), default=0)
    emit(uni, f"{step.key}:recap", "recap", sim_id=step.key, season=plan.season, day=day, headline=headline,
         situation=situation, leagues=leagues, friends=friend_rows)


def milestones(uni, step, sim):
    for pid, lines in sim["boxes"].items():
        friend = uni["players"][pid]
        played = [l for l in lines if l.get("min", 1) > 0]
        prev = sim["flags"].get(pid, {}).get("career_high")
        best = max((l["pts"] for l in played), default=0)
        if prev is not None and best > prev:
            opp = next((l["opp"] for l in played if l["pts"] == best), "")
            emit(uni, f"{step.key}:milestone:career_high:{pid}", "milestone", kind="career_high", player_id=pid,
                 name=friend["name"], team=team_card(uni, friend["team"]), stat="points", value=best, prev=prev,
                 opp=stories.full_name(uni["teams"].get(opp)), title="New career high")
        career = friend.get("career", {})
        for mark in CAREER_TOTALS:
            if career.get("pts", 0) >= mark and mark not in career.setdefault("milestones", []):
                career["milestones"].append(mark)
                emit(uni, f"milestone:career_total:{pid}:{mark}", "milestone", kind="career_total", player_id=pid,
                     name=friend["name"], team=team_card(uni, friend["team"]), stat="career points", value=mark,
                     title="Career milestone")


def news(uni, hub, step, sim, templates):
    seen = uni.setdefault("streak_seen", {})
    standings = {tid: row for league in sim["standings"].values() for tid, row in league.items()}
    items = list(sim["news"]) + stories.streak_news(standings, uni["teams"], seen)
    for tid, row in standings.items():
        seen[tid] = row.get("streak", "")
    for item in stories.news_items(templates, items, hub.seed, step.key):
        if all(n["key"] != item["key"] for n in uni["news"]):
            uni["news"].append(item)
    del uni["news"][:-200]
