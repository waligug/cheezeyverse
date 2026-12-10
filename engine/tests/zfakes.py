"""A stand-in for the node ZenGM runner: same input and output shape, scores from the game's seed."""
import random


class FakeRunner:
    def __init__(self):
        self.calls = 0

    def __call__(self, payload):
        self.calls += 1
        out = []
        for g in payload["games"]:
            rng = random.Random(g["seed"])
            teams = []
            for side in ("home", "away"):
                t = g[side]
                players, total = [], 0
                for n, p in enumerate(t["players"]):
                    minutes = max(0.0, 34 - n * 3.5) if n < 10 else 0.0
                    fga = int(minutes // 3)
                    fg = rng.randint(0, fga)
                    tpa = fga // 3
                    tp = min(fg, rng.randint(0, tpa))
                    fta = rng.randint(0, 6) if minutes else 0
                    ft = rng.randint(0, fta)
                    pts = 2 * fg + tp + ft
                    total += pts
                    players.append({"id": p["id"], "name": p["name"], "stat": {
                        "min": minutes, "pts": pts, "fg": fg, "fga": fga, "tp": tp, "tpa": tpa, "ft": ft, "fta": fta,
                        "orb": rng.randint(0, 2) if minutes else 0, "drb": rng.randint(0, 6) if minutes else 0,
                        "ast": rng.randint(0, 5) if minutes else 0, "stl": rng.randint(0, 2) if minutes else 0,
                        "blk": rng.randint(0, 1) if minutes else 0, "tov": rng.randint(0, 3) if minutes else 0,
                        "pf": rng.randint(0, 4) if minutes else 0, "pm": 0, "gs": 1 if n < 5 else 0}})
                teams.append({"id": t["id"], "pts": total, "qtrs": [total // 4] * 3 + [total - 3 * (total // 4)],
                              "stat": {}, "players": players})
            if teams[0]["pts"] == teams[1]["pts"]:
                teams[0]["pts"] += 1
                teams[0]["players"][0]["stat"]["pts"] += 1
                teams[0]["players"][0]["stat"]["ft"] += 1
                teams[0]["players"][0]["stat"]["fta"] += 1
            out.append({"gid": g["gid"], "day": g["day"], "overtimes": 0, "teams": teams, "clutch": []})
        return out

    def contests(self, payload):
        out = {}
        for key in ("three", "dunk"):
            players = [{"pid": p["pid"], "name": p["name"], "tid": p["tid"]} for p in payload[key]]
            out[key] = {"players": players, "rounds": [], "winner": 0} if len(players) >= 2 else None
        return out
