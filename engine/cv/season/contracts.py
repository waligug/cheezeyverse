"""Pro contracts: rookie deals by draft slot, market deals from overall and age, a salary cap, and a free
agency where AI teams bid and friends pick from offers. A contract is a list of {year, salary}, one row per
season it covers, the same shape the site already shows."""
from __future__ import annotations

from .fans import contract_boost
from .generate import overall
from .seats import Seats, league_teams, season_of
from .util import clamp, rng_for

CAP = 140_000_000
CAP_HOLD = 1.1
MIN_SALARY = 1_100_000
MAX_SALARY = 45_000_000
ROOKIE_TOP, ROOKIE_LATE, ROOKIE_SECOND = 11_000_000, 2_800_000, 1_400_000
OFFERS = 3
RESIGN_BASE = 0.55


def money(n):
    return int(round(n / 50_000) * 50_000)


def market_value(p):
    x = clamp((overall(p) - 50) / 30, 0, 1)
    value = MIN_SALARY + (MAX_SALARY - MIN_SALARY) * x ** 2
    age = p.get("age", 25)
    value *= 0.7 if age >= 34 else 0.85 if age >= 31 else 1.0
    return money(clamp(value, MIN_SALARY, MAX_SALARY))


def years_for(p, rng):
    age = p.get("age", 25)
    if age <= 24:
        return 4
    if age <= 28:
        return rng.choice((3, 4))
    return rng.choice((2, 3)) if age <= 31 else rng.choice((1, 2))


def deal(first_season, salary, years):
    return [{"year": first_season + i, "salary": money(salary)} for i in range(years)]


def rookie_deal(first_season, pick_no, teams):
    if pick_no <= teams:
        share = ((teams - pick_no) / max(1, teams - 1)) ** 1.5
        return deal(first_season, ROOKIE_LATE + (ROOKIE_TOP - ROOKIE_LATE) * share, 4)
    return deal(first_season, ROOKIE_SECOND, 2)


def salary_in(p, season):
    return next((row["salary"] for row in p.get("contract") or [] if row["year"] == season), 0)


def years_left(p, season):
    return sum(1 for row in p.get("contract") or [] if row["year"] >= season)


def payroll(roster, season):
    return sum(salary_in(p, season) for p in roster)


def room(roster, season, cap=CAP):
    return cap - payroll(roster, season)


def sign(p, first_season, salary, years):
    p["contract"] = deal(first_season, salary, years)


def give_minimum(p, first_season, years=1):
    if p.get("level") == "pro" and not years_left(p, first_season):
        sign(p, first_season, MIN_SALARY, years)


def seed_contracts(uni, seed="cv"):
    """A new universe: every pro player already partway through a deal, no team far over the cap."""
    season = season_of(uni)
    for tid in league_teams(uni, "pro"):
        roster = sorted((p for p in uni["players"].values() if p.get("team") == tid and p["status"] == "active"),
                        key=lambda p: p["id"])
        for p in roster:
            rng = rng_for(seed, "seed_contract", p["id"])
            years = years_for(p, rng)
            sign(p, season, market_value(p), rng.randint(1, years))
        total = payroll(roster, season)
        if total > CAP * CAP_HOLD:
            scale = CAP * CAP_HOLD / total
            for p in roster:
                p["contract"] = [dict(r, salary=money(max(MIN_SALARY, r["salary"] * scale))) for r in p["contract"]]


def expiring(uni, season):
    return [p for p in sorted(uni["players"].values(), key=lambda p: p["id"])
            if p["status"] == "active" and p.get("level") == "pro" and not years_left(p, season + 1)]


def make_offers(uni, cfg):
    """Friends whose deal ends this season get up to three offers, their own team's among them."""
    season, seats = season_of(uni), Seats(uni, cfg)
    book = uni.setdefault("contract_offers", {})
    made = []
    for p in expiring(uni, season):
        if not p.get("friend") or book.get(p["id"], {}).get("season") == season:
            continue
        rng = rng_for(cfg.seed, "fa_offers", season, p["id"])
        value = market_value(p) * contract_boost(uni, p)
        bids = []
        for tid in league_teams(uni, "pro"):
            space = room(seats.rosters[tid], season + 1) + (salary_in(p, season) if tid == p["team"] else 0)
            if tid != p["team"] and not seats.has_real_seat(tid):
                continue
            pay = money(clamp(value * rng.uniform(0.85, 1.15), MIN_SALARY, max(MIN_SALARY, space)))
            bids.append((pay + (value * 0.1 if tid == p["team"] else 0) + rng.random(), tid, pay))
        bids.sort(reverse=True)
        own = [b for b in bids if b[1] == p["team"]]
        picked = (own + [b for b in bids if b[1] != p["team"]])[:OFFERS]
        book[p["id"]] = {"season": season, "pick": None, "options": [
            {"team": tid, "salary": pay, "years": years_for(p, rng)} for _, tid, pay in sorted(picked, reverse=True)]}
        made.append(p["id"])
    return made


def free_agency(uni, cfg, seats=None):
    """Runs once per offseason after the draft: re-sign or let go, friends take their pick, AI teams bid."""
    season, seats = season_of(uni), seats or Seats(uni, cfg)
    nxt = season + 1
    signed, released, friends = [], [], []
    for p in expiring(uni, season):
        rng = rng_for(cfg.seed, "resign", season, p["id"])
        if p.get("friend"):
            offer = uni.get("contract_offers", {}).get(p["id"]) or {"options": [
                {"team": p["team"], "salary": MIN_SALARY, "years": 1}]}
            choice = next((o for o in offer["options"] if o["team"] == offer.get("pick")), None) \
                or max(offer["options"], key=lambda o: (o["salary"] * o["years"], o["team"] == p["team"]))
            if choice["team"] != p["team"]:
                seats.room_for_friend(choice["team"])
                seats.place(p, choice["team"])
                p.setdefault("history", []).append({"season": season, "event": "signed", "team": choice["team"]})
            sign(p, nxt, choice["salary"], choice["years"])
            friends.append(p["id"])
            continue
        roster = seats.rosters.get(p["team"], [])
        median = sorted(overall(x) for x in roster)[len(roster) // 2] if roster else 0
        value = market_value(p)
        keep = room(roster, nxt) + salary_in(p, season) >= value - CAP * (CAP_HOLD - 1) \
            and rng.random() < RESIGN_BASE + 0.04 * (overall(p) - median)
        if keep:
            sign(p, nxt, value, years_for(p, rng))
            signed.append(p["id"])
        else:
            seats.release(p, "fa")
            p["contract"] = []
            released.append(p["id"])
    added = sign_free_agents(uni, cfg, seats, nxt)
    return {"resigned": len(signed), "released": len(released), "friends": friends, "signed_fa": added}


def sign_free_agents(uni, cfg, seats, first_season):
    pool = sorted((p for p in uni["players"].values() if p["status"] == "fa" and p.get("level") == "pro"
                   and not p.get("friend")), key=lambda p: (-overall(p), p["id"]))
    target = cfg.roster_cap - cfg.spare_target
    added = 0
    for p in pool:
        value = market_value(p)
        teams = [t for t in league_teams(uni, "pro") if seats.count(t) < target]
        rich = [t for t in teams if room(seats.rosters[t], first_season) >= value]
        if rich:
            tid = max(rich, key=lambda t: (room(seats.rosters[t], first_season), t))
            seats.place(p, tid)
            sign(p, first_season, value, years_for(p, rng_for(cfg.seed, "fa", first_season, p["id"])))
            added += 1
        elif teams and value <= MIN_SALARY * 3:
            tid = min(teams, key=lambda t: (seats.count(t), t))
            seats.place(p, tid)
            sign(p, first_season, MIN_SALARY, 1)
            added += 1
    return added


def contract_audit(uni, season=None):
    season, problems = season or season_of(uni), []
    for tid in league_teams(uni, "pro"):
        roster = [p for p in uni["players"].values() if p.get("team") == tid and p["status"] == "active"]
        total = payroll(roster, season)
        if total > CAP * 1.35:
            problems.append(f"{tid} payroll {total / 1e6:.1f}M is far over the {CAP / 1e6:.0f}M cap")
        unpaid = [p["name"] for p in roster if not salary_in(p, season)]
        if unpaid:
            problems.append(f"{tid} has players with no contract this season: {', '.join(unpaid[:3])}")
    return problems
