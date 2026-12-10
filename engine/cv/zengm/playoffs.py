"""Seeded bracket, series of any length, games scheduled a few days apart."""
from __future__ import annotations

from .world import ranked

HOME_PATTERN = (True, True, False, False, True, False, True)


def bracket_order(n):
    order = [1, 2]
    while len(order) < n:
        size = len(order) * 2
        order = [x for s in order for x in (s, size + 1 - s)]
    return order


def round_names(count):
    names = ["Finals", "Semifinals", "Quarterfinals", "First round"]
    return [names[count - 1 - i] if count - 1 - i < len(names) else f"Round {i + 1}" for i in range(count)]


def start(world, day):
    n = min(world["rules"]["playoff_teams"], len(world["teams"]))
    while n & (n - 1):
        n -= 1
    seeds = ranked(world)[:n]
    order = bracket_order(n)
    series = [{"a": {"seed": order[i], "team": seeds[order[i] - 1], "wins": 0},
               "b": {"seed": order[i + 1], "team": seeds[order[i + 1] - 1], "wins": 0}} for i in range(0, n, 2)]
    lengths = list(world["rules"]["series"])
    count = max(1, n.bit_length() - 1)
    lengths = (lengths + [lengths[-1]] * count)[:count]
    world["playoffs"] = {"season": world["season"], "lengths": lengths, "names": round_names(count),
                         "rounds": [{"name": round_names(count)[0], "series": series}],
                         "next_day": day, "done": False, "champion": None, "runner_up": None}


def need(length):
    return length // 2 + 1


def _open(world, s):
    return any(g["phase"] == "playoffs" and str(g["gid"]) not in world["results"] and {g["home"], g["away"]} ==
               {s["a"]["team"], s["b"]["team"]} for g in world["schedule"])


def schedule_day(world, day):
    po = world["playoffs"]
    if po is None or po["done"] or day < po["next_day"]:
        return []
    rnd = len(po["rounds"]) - 1
    target, added = need(po["lengths"][rnd]), []
    for s in po["rounds"][rnd]["series"]:
        if max(s["a"]["wins"], s["b"]["wins"]) >= target or _open(world, s):
            continue
        game_no = s["a"]["wins"] + s["b"]["wins"]
        top_home = HOME_PATTERN[game_no % len(HOME_PATTERN)] if po["lengths"][rnd] > 1 else True
        home, away = (s["a"], s["b"]) if top_home else (s["b"], s["a"])
        g = {"gid": world["next_gid"], "day": day, "home": home["team"], "away": away["team"], "phase": "playoffs",
             "neutral": po["lengths"][rnd] == 1 and rnd == len(po["names"]) - 1}
        world["next_gid"] += 1
        world["schedule"].append(g)
        added.append(g)
    if added:
        po["next_day"] = day + world["rules"]["series_gap"]
    return added


def after_game(world, game, result):
    po = world["playoffs"]
    rnd = len(po["rounds"]) - 1
    target = need(po["lengths"][rnd])
    winner = game["home"] if result["home"] > result["away"] else game["away"]
    for s in po["rounds"][rnd]["series"]:
        if winner in (s["a"]["team"], s["b"]["team"]) and {game["home"], game["away"]} == {s["a"]["team"], s["b"]["team"]}:
            (s["a"] if s["a"]["team"] == winner else s["b"])["wins"] += 1
    series = po["rounds"][rnd]["series"]
    if any(max(s["a"]["wins"], s["b"]["wins"]) < target for s in series):
        return
    winners = [s["a"] if s["a"]["wins"] >= target else s["b"] for s in series]
    if len(series) == 1:
        s = series[0]
        po["done"], po["champion"] = True, winners[0]["team"]
        po["runner_up"] = s["b"]["team"] if winners[0] is s["a"] else s["a"]["team"]
        return
    nxt = [{"a": {**winners[i], "wins": 0}, "b": {**winners[i + 1], "wins": 0}} for i in range(0, len(winners), 2)]
    for s in nxt:
        if s["b"]["seed"] < s["a"]["seed"]:
            s["a"], s["b"] = s["b"], s["a"]
    po["rounds"].append({"name": po["names"][rnd + 1], "series": nxt})
    po["next_day"] = max(po["next_day"], game["day"] + world["rules"]["series_gap"])
