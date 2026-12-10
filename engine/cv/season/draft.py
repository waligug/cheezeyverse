from .generate import board_score, overall
from .placement import best_open_team, is_senior, promote
from .seats import league_teams, season_of, win_pct
from .util import rng_for

PASS_MARGIN = 2.0


def declare(uni, cfg):
    rng = rng_for(cfg.seed, "declare", season_of(uni))
    college = sorted((p for p in uni["players"].values()
                      if p["status"] == "active" and p["level"] == "college"), key=lambda p: p["id"])
    scores = {p["id"]: board_score(p, None) for p in college}
    juniors = sorted(scores.values(), reverse=True)
    cutoff = juniors[max(0, int(len(juniors) * cfg.early_declare_frac) - 1)] if juniors else 0
    wants = set(uni.get("declares", []))
    pool = []
    for p in college:
        senior = is_senior(p, cfg)
        early = p["id"] in wants if p["friend"] else (scores[p["id"]] >= cutoff and rng.random() < 0.6)
        if senior or (early and p["class_year"] >= 2):
            p["draft_season"] = season_of(uni)
            pool.append(p["id"])
    uni.setdefault("draft_pool", {})[str(season_of(uni))] = pool
    return pool


def draft_order(uni, cfg):
    rng = rng_for(cfg.seed, "order", season_of(uni))
    teams = sorted(league_teams(uni, "pro"), key=lambda t: (win_pct(uni["teams"][t]), t))
    top = cfg.lottery_top
    if top > 1:
        head, rest = teams[:top], teams[top:]
        weights = {t: 1.0 - win_pct(uni["teams"][t]) + 0.05 for t in head}
        drawn = []
        while head:
            pick = rng.choices(head, [weights[t] for t in head])[0]
            head.remove(pick)
            drawn.append(pick)
        teams = drawn + rest
    return teams


def run_draft(uni, cfg, seats):
    season = season_of(uni)
    pool_ids = list(uni["draft_pool"][str(season)])
    rng = rng_for(cfg.seed, "board", season)
    players = uni["players"]
    boards = {pid: board_score(players[pid], rng, noise=3.0) for pid in sorted(pool_ids)}
    available = set(pool_ids)
    order = draft_order(uni, cfg)
    log = []
    for rnd in range(1, cfg.draft_rounds + 1):
        for slot, tid in enumerate(order, 1):
            if not available:
                break
            ranked = sorted(available, key=lambda pid: (-(boards[pid] + 0.15 * _need(players[pid], tid, seats)), pid))
            best = next((pid for pid in ranked if _acceptable(players[pid], tid, seats)), None)
            if best is None:
                continue
            p = players[best]
            if p["friend"]:
                seats.room_for_friend(tid)
            else:
                seats.make_room(tid, cfg.roster_cap - cfg.spare_target)
            available.discard(best)
            promote(uni, p, "pro", tid, cfg)
            seats.place(p, tid)
            log.append({"round": rnd, "pick": slot, "team": tid, "player": best})
    uni.setdefault("draft", {})[str(season)] = log
    return log, available, boards


def _acceptable(player, tid, seats):
    if player["friend"]:
        return seats.has_real_seat(tid)
    if seats.free_for_ai(tid) > 0:
        return True
    worst = seats._worst_ai(tid)
    return worst is not None and overall(worst) + PASS_MARGIN < overall(player)


def _need(player, tid, seats):
    same = sum(1 for p in seats.rosters[tid] if p["pos"] == player["pos"])
    return max(0, 3 - same) * 5


def clear_undrafted(uni, cfg, seats, remaining):
    rng = rng_for(cfg.seed, "udfa", season_of(uni))
    signed, cut = [], []
    for pid in sorted(remaining):
        p = uni["players"][pid]
        if not is_senior(p, cfg):
            continue
        if p["friend"]:
            tid = best_open_team(uni, p, "pro", seats, rng)
            seats.room_for_friend(tid)
            promote(uni, p, "pro", tid, cfg)
            seats.place(p, tid)
            signed.append(pid)
        else:
            seats.release(p, "fa")
            cut.append(pid)
    return {"udfa_friends": signed, "undrafted_ai": cut}
