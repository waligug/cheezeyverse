"""Player of the Week and end-of-season awards from our own box scores."""
from __future__ import annotations

from ..export.qualify import shown
from ..season.challenges import on_floor
from .world import ranked, record


def eff(t):
    missed = t.get("fga", 0) - t.get("fgm", 0) + t.get("fta", 0) - t.get("ftm", 0)
    return t.get("pts", 0) + t.get("reb", 0) + t.get("ast", 0) + t.get("stl", 0) + t.get("blk", 0) - t.get("tov", 0) - missed


def _ratio(t, key):
    return t.get(key, 0) / max(1, t.get("gp", 0))


def _per_game(t, key):
    """For display only, rounded the way the site rounds. Rankings use _ratio."""
    return shown(_ratio(t, key), 1)


NOT_STATS = {"gs", "played", "injury", "injured"}


def _sum_lines(lines):
    out = {"gp": 0}
    for line in lines:
        if not on_floor(line):
            continue
        out["gp"] += 1
        for k, v in line.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in NOT_STATS:
                out[k] = out.get(k, 0) + v
    return out


def player_of_week(world, first_day, last_day):
    games = [g for g in world["schedule"] if g["phase"] == "regular" and first_day <= g["day"] <= last_day
             and str(g["gid"]) in world["boxes"]]
    lines = {}
    for g in games:
        for side in world["boxes"][str(g["gid"])]["teams"]:
            for p in side["players"]:
                lines.setdefault(p["sid"], []).append(p["line"])
    if not lines:
        return None
    best = max(lines, key=lambda sid: (eff(_sum_lines(lines[sid])) / max(1, _sum_lines(lines[sid])["gp"]), -int(sid)))
    t = _sum_lines(lines[best])
    p = world["players"].get(str(best), {})
    return {"day": last_day, "sid": best, "pos": p.get("pos", ""), "ppg": _per_game(t, "pts"), "rpg": _per_game(t, "reb"),
            "apg": _per_game(t, "ast"), "spg": _per_game(t, "stl"), "bpg": _per_game(t, "blk")}


def season_awards(world):
    stats, players = world["stats"], world["players"]
    most = max((s["gp"] for s in stats.values()), default=0)
    pool = [sid for sid, s in stats.items() if s["gp"] >= max(1, most // 2)]
    wins = record(world)
    order = ranked(world, wins)

    def value(sid):
        s = stats[sid]
        team = s.get("team")
        bonus = (len(order) - order.index(team)) / len(order) if team in order else 0
        return eff(s) / max(1, s["gp"]) * (1 + 0.15 * bonus)

    def defense(sid):
        s = stats[sid]
        return (s.get("stl", 0) * 1.5 + s.get("blk", 0) * 1.5 + s.get("reb", 0) * 0.2) / max(1, s["gp"]) + value(sid) * 0.1

    out = []

    def add(award, group, tier, sids):
        for sid in sids:
            out.append({"award": award, "group": group, "tier": tier, "sid": sid, "pos": players.get(sid, {}).get("pos", "")})

    by_value = sorted(pool, key=lambda sid: (-value(sid), sid))
    by_defense = sorted(pool, key=lambda sid: (-defense(sid), sid))
    rookies = [sid for sid in by_value if players.get(sid, {}).get("rookie")]
    bench = [sid for sid in sorted(pool, key=lambda sid: (-_ratio(stats[sid], "pts"), sid))
             if stats[sid].get("gs", 0) * 2 < stats[sid]["gp"]]
    improved = sorted([sid for sid in pool if players.get(sid, {}).get("last_eff") is not None],
                      key=lambda sid: (-(eff(stats[sid]) / max(1, stats[sid]["gp"]) - players[sid]["last_eff"]), sid))
    for award, group, sids in (("Most Valuable Player", "major", by_value[:1]), ("Rookie of the Year", "major", rookies[:1]),
                               ("Defender of the Year", "major", by_defense[:1]), ("6th Man of the Year", "major", bench[:1]),
                               ("Most Improved Player", "major", improved[:1])):
        add(award, group, 0, sids)
    for tier, name in enumerate(("1st", "2nd", "3rd"), 1):
        add(f"All-League {name} Team", "all_league", tier, by_value[(tier - 1) * 5:tier * 5])
    for tier, name in enumerate(("1st", "2nd"), 1):
        add(f"All-Defense {name} Team", "all_defense", tier, by_defense[(tier - 1) * 5:tier * 5])
        add(f"All-Rookie {name} Team", "all_rookie", tier, rookies[(tier - 1) * 5:tier * 5])
    return out


def finals_mvp(world):
    po = world.get("playoffs") or {}
    champ = po.get("champion")
    if not champ:
        return None
    lines = {}
    for g in world["schedule"]:
        box = world["boxes"].get(str(g["gid"]))
        if g["phase"] != "playoffs" or not box:
            continue
        for side in box["teams"]:
            if side["tid"] == champ:
                for p in side["players"]:
                    lines.setdefault(p["sid"], []).append(p["line"])
    if not lines:
        return None
    return max(lines, key=lambda sid: (eff(_sum_lines(lines[sid])), -int(sid)))
