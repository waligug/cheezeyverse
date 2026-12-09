import re

from .util import rng_for

SLOT = re.compile(r"\{(\w+)\}")
BLOWOUT, CLOSE, STREAK_MIN, BIG_NIGHT, FRIEND_BIG_NIGHT = 20, 3, 5, 40, 30


def full_name(team):
    if not team:
        return ""
    return team.get("name") or f"{team.get('city', '')} {team.get('nickname', '')}".strip() or team.get("id", "")


def pool(templates, file, situation, part=None):
    data = templates.get(file, {}).get("situations", {}).get(situation)
    if isinstance(data, dict):
        data = data.get(part or "headlines")
    return [t for t in (data or []) if isinstance(t, str)]


def fill(text, values):
    return SLOT.sub(lambda m: str(values.get(m.group(1), "")), text)


def choose(templates, file, situation, values, rng, part=None, avoid=()):
    have = {k for k, v in values.items() if v not in (None, "")}
    usable = [t for t in pool(templates, file, situation, part) if set(SLOT.findall(t)) <= have]
    fresh = [t for t in usable if t not in avoid]
    if not (fresh or usable):
        return None
    return fill(rng.choice(fresh or usable), values)


def score_text(winner, loser):
    return f"{max(winner, loser)}-{min(winner, loser)}"


def game_values(game, teams):
    home, away = teams[game["home"]], teams[game["away"]]
    win_home = game["home_score"] > game["away_score"]
    winner, loser = (home, away) if win_home else (away, home)
    return {"team": full_name(winner), "opp": full_name(loser), "score": score_text(game["home_score"], game["away_score"]),
            "margin": abs(game["home_score"] - game["away_score"]), "winner_id": winner["id"], "loser_id": loser["id"]}


def best_lines(box, friends):
    out = []
    for name, lines in box.items():
        for line in lines:
            out.append((name, line, name in friends))
    return out


def pick_situation(games, teams, box, friends, standings):
    if not games:
        return "blowout_win", {}
    friend_teams = {line["team"] for name, lines in box.items() if name in friends for line in lines}
    for game in games:
        if game["home"] in friend_teams and game["away"] in friend_teams and game["home"] != game["away"]:
            home_friend = next(n for n, ls in box.items() if n in friends and any(l["team"] == game["home"] for l in ls))
            away_friend = next(n for n, ls in box.items() if n in friends and any(l["team"] == game["away"] for l in ls))
            values = game_values(game, teams)
            values.update(name=home_friend, friend=away_friend, friend_team=full_name(teams[game["away"]]))
            return "friend_vs_friend", values
    lines = best_lines(box, friends)
    triples = [(n, l, f) for n, l, f in lines if sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if l.get(k, 0) >= 10) >= 3]
    if triples:
        n, l, _ = max(triples, key=lambda t: (t[2], t[1].get("pts", 0)))
        return "triple_double", {"name": n, "pts": l["pts"], "reb": l["reb"], "ast": l["ast"], "team": full_name(teams.get(l["team"]))}
    big = [(n, l, f) for n, l, f in lines if l.get("pts", 0) >= (FRIEND_BIG_NIGHT if f else BIG_NIGHT)]
    if big:
        n, l, _ = max(big, key=lambda t: (t[2], t[1]["pts"]))
        return "big_scoring_night", {"name": n, "pts": l["pts"], "team": full_name(teams.get(l["team"])),
                                     "opp": full_name(teams.get(l.get("opp")))}
    streaks = sorted(((int(r["streak"][1:] or 0), r["streak"][0], tid) for tid, r in standings.items()
                      if r.get("streak", "")[:1] in ("W", "L") and r["streak"][1:].isdigit()), reverse=True)
    if streaks and streaks[0][0] >= STREAK_MIN:
        count, kind, tid = streaks[0]
        return ("winning_streak" if kind == "W" else "losing_streak"), {"team": full_name(teams.get(tid)), "streak": count}
    ranked = sorted(games, key=lambda g: -abs(g["home_score"] - g["away_score"]))
    values = game_values(ranked[0], teams)
    winner_pct = _pct(standings.get(values["winner_id"]))
    upsets = [g for g in games if _pct(standings.get(game_values(g, teams)["winner_id"])) + 0.25 <
              _pct(standings.get(game_values(g, teams)["loser_id"]))]
    if upsets:
        return "upset", game_values(upsets[0], teams)
    if values["margin"] >= BLOWOUT:
        return "blowout_win", values
    close = [g for g in games if abs(g["home_score"] - g["away_score"]) <= CLOSE]
    if close:
        return "close_win", game_values(close[0], teams)
    return "blowout_win", values


def _pct(row):
    if not row:
        return 0.5
    games = row.get("w", 0) + row.get("l", 0)
    return row.get("w", 0) / games if games else 0.5


def recap_headline(templates, games, teams, box, friends, standings, seed, sim_id):
    rng = rng_for(seed, "recap", sim_id)
    situation, values = pick_situation(games, teams, box, friends, standings)
    text = choose(templates, "recap", situation, values, rng) or choose(templates, "recap", "blowout_win", values, rng)
    return situation, text or "", values


def friend_blurb(templates, situation, values, rng):
    return choose(templates, "recap", situation, values, rng, part="lines") or ""


def news_items(templates, items, seed, sim_id):
    rng = rng_for(seed, "news", sim_id)
    out = []
    for item in items:
        text = choose(templates, "news", item["kind"], item["values"], rng)
        if text:
            out.append({"kind": item["kind"], "headline": text, "values": item["values"],
                        "key": f"{sim_id}:{item['kind']}:{item.get('ref', '')}"})
    return out


def streak_news(standings, teams, previous):
    out = []
    for tid, row in sorted(standings.items()):
        streak = row.get("streak", "")
        count = int(streak[1:]) if streak[1:].isdigit() else 0
        if count >= STREAK_MIN and streak[0] in ("W", "L") and previous.get(tid) != streak:
            kind = "team_hot_streak" if streak[0] == "W" else "team_cold_streak"
            out.append({"kind": kind, "ref": tid, "values": {"team": full_name(teams.get(tid)), "streak": count}})
    return out
