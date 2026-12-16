"""Who counts on a leaderboard. Shooting floors are attempts per team game, scaled to each league's game length,
the way real leagues set a season minimum that grows with games played."""
import math
from decimal import ROUND_HALF_UP, Decimal

GAMES_SHARE = 0.5
SHOT_FLOORS = {"pro": {"fga": 8.0, "tpa": 3.0, "fta": 2.0},
               "college": {"fga": 5.5, "tpa": 2.0, "fta": 1.5},
               "prep": {"fga": 4.5, "tpa": 1.5, "fta": 1.2}}
PCT_LEADERS = (("fg_pct", "FG%", "fgm", "fga"), ("ft_pct", "FT%", "ftm", "fta"), ("tp_pct", "3P%", "tpm", "tpa"))
LEADER_ROWS = 10


def team_games(source):
    return max((r["w"] + r["l"] for r in source.rosters.values()), default=0)


def season_length(source):
    """Regular-season games each team is scheduled to play (the most any team has)."""
    count = {}
    for g in source.games:
        if g["phase"] == "regular":
            for side in ("home", "away"):
                count[g[side]] = count.get(g[side], 0) + 1
    return max(count.values(), default=0)


def season_over(source):
    regular = [g for g in source.games if g["phase"] == "regular"]
    return bool(regular) and all(g["played"] for g in regular)


def leader_rules(key, games):
    floors = SHOT_FLOORS.get(key, SHOT_FLOORS["pro"])
    return {"games": max(1, math.ceil(games * GAMES_SHARE)), "team_games": games,
            **{k: max(1, math.ceil(rate * games)) for k, rate in floors.items()}}


def rank_key(value, games, sid):
    """The one board order, shared with web/js/stats/leaders.js: best value, then more games, then the stable key."""
    return (-value, -games, str(sid))


def shown(value, places):
    """Rounds like JavaScript's toFixed (an exact half goes up), so the file and the site print the same number."""
    return float(Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def pct_leaders(source):
    """FG%, FT% and 3P% boards from season totals, in the shape the parsed leader pages use."""
    rules = leader_rules(source.key, team_games(source))
    pool = [(p, ref, roster) for ref, roster in source.rosters.items() for p in roster["players"]
            if p["season"].get("gp", 0) >= rules["games"]]
    out = []
    for key, label, made, tried in PCT_LEADERS:
        ok = [(p, ref, r) for p, ref, r in pool if p["season"].get(tried, 0) >= rules[tried]]
        ok.sort(key=lambda x: rank_key(x[0]["season"][made] / x[0]["season"][tried], x[0]["season"]["gp"], x[0]["fbpb_id"]))
        out.append({"key": key, "label": label, "rows": [
            {"rank": n, "fbpb_id": p["fbpb_id"], "name": p["name"], "team_ref": ref, "team_name": r["team_name"],
             "value": shown(p["season"][made] / p["season"][tried], 3), "made": p["season"][made], "tried": p["season"][tried]}
            for n, (p, ref, r) in enumerate(ok[:LEADER_ROWS], 1)]})
    return out


COUNTING = ("pts", "reb", "ast", "stl", "blk", "tov", "min")


def counting_leaders(source, keys):
    """Per-game boards from the same roster rows and games floor as stats.json, so the Leagues page agrees."""
    from .build_gamelog import player_totals
    rules = leader_rules(source.key, team_games(source))
    pool = [(p, ref, r, player_totals(p)) for ref, r in source.rosters.items() for p in r["players"]
            if p["season"].get("gp", 0) >= rules["games"]]
    out = {}
    for key in keys:
        ranked = sorted(pool, key=lambda x: rank_key(x[3][key] / x[0]["season"]["gp"], x[0]["season"]["gp"], x[0]["fbpb_id"]))
        out[key] = [{"rank": n, "fbpb_id": p["fbpb_id"], "name": p["name"], "team_ref": ref, "team_name": r["team_name"],
                     "value": shown(t[key] / p["season"]["gp"], 1)} for n, (p, ref, r, t) in enumerate(ranked[:LEADER_ROWS], 1)]
    return out


def leaders_of(source):
    """Counting boards rebuilt from roster rows and shooting boards rebuilt on our floors."""
    if not source.rosters:
        return list(source.leaders)
    counting = counting_leaders(source, [c["key"] for c in source.leaders if c["key"] in COUNTING])
    rebuilt = {c["key"]: c for c in pct_leaders(source)}
    rebuilt.update({c["key"]: {**c, "rows": counting[c["key"]]} for c in source.leaders if c["key"] in counting})
    out = [rebuilt.pop(c["key"], c) if c["key"] in rebuilt else c for c in source.leaders]
    return out + list(rebuilt.values())


def season_record_floor(played, length, final):
    """Games a player needs for a season average to count as a record: 70% of the schedule once the season
    is over; while it runs, 70% of games so far and never under a quarter of the schedule."""
    if final or not played:
        return max(1, math.ceil(0.7 * (length or played)))
    return max(1, math.ceil(0.7 * played), math.ceil(0.25 * (length or played)))
