from dataclasses import dataclass, field

from . import cards as cards_mod
from . import contracts as money
from . import draft as draft_mod
from . import fans as fans_mod
from . import height as height_mod
from .constants import LEAGUE_YEARS
from . import journal as jr
from . import moves
from . import placement
from . import summer as summer_mod
from .generate import develop_ai, new_player, overall
from .audit import rating_audit
from .names import taken_names
from .seats import Seats, league_teams, season_of, seat_room
from .training import apply_sim_training
from .util import clamp, rng_for, stable_hash


class OffseasonError(Exception):
    pass


@dataclass
class ProgressionConfig:
    roster_cap: int = 15
    spare_target: int = 3
    min_roster: int = 10
    draft_rounds: int = 2
    lottery_top: int = 0
    early_declare_frac: float = 0.1
    prep_max_age: int = 17
    college_max_age: int = 22
    retire_age: int = 33
    offseason_growth_sims: int = 3
    respec_days: int = 7
    seed: str = "cv"
    tree: dict | None = None
    training: dict | None = None
    sliders: dict | None = None
    height_per_inch: dict | None = None
    contracts: bool = False
    summer: dict | None = None
    summer_fill: object = None

    def fingerprint(self):
        skip = ("tree", "training", "sliders", "height_per_inch", "summer", "summer_fill")
        return {k: v for k, v in self.__dict__.items() if k not in skip}


def _live(uni, level=None):
    return sorted((p for p in uni["players"].values()
                   if p["status"] == "active" and (level is None or p["level"] == level)),
                  key=lambda p: p["id"])


def step_pro_retirements(uni, cfg):
    seats = Seats(uni, cfg)
    retired = []
    jobless = sorted((p for p in uni["players"].values() if p["status"] == "fa" and p["level"] == "pro"), key=lambda p: p["id"])
    for p in _live(uni, "pro") + jobless:
        if p["friend"]:
            continue
        chance = clamp((p["age"] - cfg.retire_age) * 0.2 + (55 - overall(p)) * 0.01 + (0.4 if p["status"] == "fa" else 0), 0, 0.95)
        if p["age"] >= 40 or rng_for(cfg.seed, "retire", season_of(uni), p["id"]).random() < chance:
            seats.release(p, "retired")
            retired.append(p["id"])
    return {"retired": retired}


def step_college_offers(uni, cfg):
    return {"made": placement.make_college_offers(uni, cfg, Seats(uni, cfg))}


def step_declare(uni, cfg):
    return {"declared": len(draft_mod.declare(uni, cfg))}


def step_draft(uni, cfg):
    seats = Seats(uni, cfg)
    log, remaining, _ = draft_mod.run_draft(uni, cfg, seats)
    cleared = draft_mod.clear_undrafted(uni, cfg, seats, remaining)
    if cfg.contracts:
        teams = len(league_teams(uni, "pro"))
        for row in log:
            p = uni["players"][row["player"]]
            p["contract"] = money.rookie_deal(season_of(uni) + 1, (row["round"] - 1) * teams + row["pick"], teams)
        for pid in cleared["udfa_friends"]:
            money.sign(uni["players"][pid], season_of(uni) + 1, money.MIN_SALARY, 2)
    return {"picks": len(log), **{k: len(v) for k, v in cleared.items()}}


def step_free_agency(uni, cfg):
    if not cfg.contracts:
        return {}
    return money.free_agency(uni, cfg)


def step_place_prep(uni, cfg):
    out = placement.place_prep_grads(uni, cfg, Seats(uni, cfg))
    return {"placed": len(out["placed"]), "ai_unplaced": len(out["ai_unplaced"])}


def step_age_up(uni, cfg):
    season = season_of(uni)
    for p in uni["players"].values():
        if p["status"] in ("retired", "ended"):
            continue
        p["age"] += 1
        if p.get("moved_season") != season and p["status"] == "active":
            p["class_year"] += 1
    return {}


GAME_DECLINE = {34: 2, 35: 3, 36: 4}
GAME_DECLINE_LATE = 5


def aging_giveback(player, cfg):
    aging = player.get("aging", 0.0)
    if not aging or player["level"] != "pro" or player["age"] < 34:
        return 0
    decline = GAME_DECLINE.get(player["age"], GAME_DECLINE_LATE)
    give = int(decline * aging + 0.5)
    for name in player["ratings"]:
        player["ratings"][name] = int(clamp(player["ratings"][name] + give, 1, 125))
    return give


def step_growth(uni, cfg):
    season = season_of(uni)
    friends, grew = 0, {}
    for p in _live(uni):
        if p["friend"]:
            inches = height_mod.grow(p, season, cfg.height_per_inch)
            if inches:
                grew[p["id"]] = inches
            if cfg.training:
                apply_sim_training(p, cfg.training, cfg.sliders, sims=cfg.offseason_growth_sims)
            aging_giveback(p, cfg)
            friends += 1
        else:
            develop_ai(p, rng_for(cfg.seed, "grow", season, p["id"]))
    return {"friends": friends, "grew": grew}


def _fill_from_pool(uni, cfg, seats, tid, rng, target):
    level = uni["teams"][tid]["league"]
    pool = sorted((p for p in uni["players"].values() if p["status"] == "fa" and level == "pro"),
                  key=lambda p: (-overall(p), p["id"]))
    added = 0
    while seats.count(tid) < target:
        if pool:
            p = pool.pop(0)
            seats.place(p, tid)
        else:
            age = {"prep": 14, "college": 18, "pro": 22}[level]
            p = new_player(rng, level, age, 1, taken=taken_names(uni), season=season_of(uni))
            uni["players"][p["id"]] = p
            seats.place(p, tid)
        if cfg.contracts:
            money.give_minimum(p, season_of(uni) + 1)
        added += 1
    return added


def step_balance(uni, cfg):
    seats = Seats(uni, cfg)
    season = season_of(uni)
    trimmed = added = 0
    for tid in sorted(uni["teams"]):
        while seats.count(tid) > cfg.roster_cap - cfg.spare_target:
            seats.trim_to_spare(tid)
            trimmed += 1
        rng = rng_for(cfg.seed, "refill", season, tid)
        level = uni["teams"][tid]["league"]
        target = cfg.roster_cap - cfg.spare_target if level == "prep" else cfg.min_roster
        added += _fill_from_pool(uni, cfg, seats, tid, rng, target)
    return {"trimmed": trimmed, "added": added}


def step_reset_records(uni, cfg):
    for team in uni["teams"].values():
        team["wins"] = team["losses"] = 0
    uni["offers"] = {}
    uni["declares"] = []
    for p in uni["players"].values():
        p["declare_early"] = False
    return {}


def verify(uni, cfg):
    problems = []
    seats = Seats(uni, cfg)
    for tid, roster in seats.rosters.items():
        if len(roster) > cfg.roster_cap - cfg.spare_target:
            problems.append(f"{tid} has {cfg.roster_cap - len(roster)} spare seats")
    for p in uni["players"].values():
        if not p["friend"]:
            continue
        team = uni["teams"].get(p.get("team"))
        if p["status"] != "active" or team is None:
            problems.append(f"friend {p['id']} unplaced (status {p['status']})")
        elif team["league"] != p["level"]:
            problems.append(f"friend {p['id']} level {p['level']} on {team['league']} team")
        elif p["class_year"] > LEAGUE_YEARS[p["level"]]:
            problems.append(f"friend {p['id']} class year {p['class_year']} past {p['level']}")
    room = seat_room(uni) or {}
    for tid, left in sorted(room.items()):
        if left < 0:
            short = [p["name"] for p in uni["players"].values() if p.get("friend") and p.get("team") == tid
                     and not any(s["claimed_by"] == p["id"] for s in uni["slots"][uni["teams"][tid]["league"]].get(tid, []))]
            problems.append(f"{tid} has {-left} reserve seat(s) too few in the save for {', '.join(sorted(short))}")
    if problems:
        raise OffseasonError("; ".join(problems))
    return {"ok": True, "teams": len(seats.rosters)}


def step_card_room(uni, cfg):
    """After growth and age-up: the card budget on his page is next season's, so it never promises an old room."""
    season = season_of(uni) + 1
    for p in uni["players"].values():
        if p.get("friend") and isinstance(p.get("card_room"), dict):
            cards_mod.refresh_room(p, season, cfg.training)
    return {"season": season}


def unplaced(uni, cfg=None):
    """Active friends with no team the universe knows, who the offseason will not seat either (prep and college
    seniors get a seat from placement or the draft). verify() would stop the offseason on them after the claim, so the
    runner names them before it and the owner fixes the seat by hand."""
    cfg = cfg or ProgressionConfig()
    return [f"friend {p['id']} ({p.get('name')}) is active with no team (team {p.get('team')!r}); fix his seat, then run again"
            for _, p in sorted(uni["players"].items())
            if p.get("friend") and p.get("status") == "active" and p.get("team") not in (uni.get("teams") or {})
            and not (p.get("level") in ("prep", "college") and placement.is_senior(p, cfg))]


def step_verify(uni, cfg):
    result = verify(uni, cfg)
    warnings = rating_audit(uni) + (money.contract_audit(uni, season_of(uni) + 1) if cfg.contracts else [])
    if warnings:
        result["warnings"] = warnings[:20]
        uni.setdefault("events", []).append({"id": f"audit:offseason:{season_of(uni)}", "type": "audit",
                                             "payload": {"sim_id": f"offseason {season_of(uni)}", "problems": warnings[:20]}})
    uni["offseason_done"] = season_of(uni)
    return result


STEPS = (
    ("summer", summer_mod.step_summer),
    ("pro_retirements", step_pro_retirements),
    ("college_offers", step_college_offers),
    ("draft_declare", step_declare),
    ("draft", step_draft),
    ("free_agency", step_free_agency),
    ("trades", moves.step_trades),
    ("place_prep_grads", step_place_prep),
    ("transfers", moves.step_transfers),
    ("age_up", step_age_up),
    ("growth", step_growth),
    ("balance_rosters", step_balance),
    ("reset_records", step_reset_records),
    ("fans_log", fans_mod.close_log),
    ("card_room", step_card_room),
    ("verify", step_verify),
)
STEP_NAMES = tuple(name for name, _ in STEPS)


def run_offseason(uni, cfg, save, stop_before=None):
    season = season_of(uni)
    if uni.get("offseason_done") == season:
        return {"ok": True, "skipped": True}
    if uni["calendar"]["phase"] != "offseason":
        raise OffseasonError(f"calendar is in {uni['calendar']['phase']}, not offseason")
    run_id = f"offseason:{season}"
    base_inputs = {"season": season, "cfg": cfg.fingerprint(), "declares": sorted(uni.get("declares", []))}
    for name, fn in STEPS:
        if name == stop_before:
            return {"ok": False, "stopped_before": name}
        inputs = dict(base_inputs, step=name)
        jr.run_step(uni, run_id, name, inputs, lambda work, fn=fn: fn(work, cfg), save)
    return {"ok": True, "journal": uni["journal"][run_id]}


def prepare_offers(uni, cfg, save):
    run_id = f"offers:{season_of(uni)}"
    inputs = {"season": season_of(uni), "step": "college_offers"}
    out = jr.run_step(uni, run_id, "college_offers", inputs, lambda w: step_college_offers(w, cfg), save)
    if cfg.contracts:
        jr.run_step(uni, run_id, "contract_offers", dict(inputs, step="contract_offers"),
                    lambda w: {"made": money.make_offers(w, cfg)}, save)
    return out
