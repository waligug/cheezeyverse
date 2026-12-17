"""Pure mapping between cv2_* rows and the engine's friend dicts."""
from ..season.constants import POTENTIAL_OF, RATINGS
from ..season.training import slider_range
from ..season.util import clamp, rng_for

SKILLS = tuple(r for r in RATINGS if r not in ("3pUsage", "Fouling"))
TENDENCY_KEYS = ("3pUsage", "Fouling")
KEY_RATING_COUNT = 5
DEFAULT_TENDENCY = {"3pUsage": 30, "Fouling": 40}
DB_SIM_KIND = {"playoffs": "playoff"}
ARCHETYPE_FOCUS = {"sniper": "shooting", "midrange": "shooting", "microwave": "shooting", "stretch_big": "shooting",
                   "slasher": "finishing", "post": "finishing", "floor_general": "passing", "lockdown": "perimeter_d",
                   "pickpocket": "perimeter_d", "rim_protector": "post_d", "glass_cleaner": "rebounding",
                   "hustle": "athleticism", "swiss_army": "athleticism"}
POSITION_FOCUS = {"PG": "handles", "SG": "shooting", "SF": "finishing", "PF": "rebounding", "C": "post_d"}


def default_focus(archetype, position, archetype2=None):
    return ARCHETYPE_FOCUS.get(archetype) or ARCHETYPE_FOCUS.get(archetype2) or POSITION_FOCUS.get(position, "athleticism")


def focus_for(row):
    return default_focus(row.get("archetype"), row.get("position"), row.get("archetype2"))


def body_from_row(friend, row):
    if friend.get("height_start") is None:
        friend["height_start"] = row.get("height_in", friend.get("height"))
    friend["height_target"] = row.get("height_target")
    friend["growth"] = row.get("growth") or "unknown"
    friend["archetype"], friend["archetype2"] = row.get("archetype"), row.get("archetype2")
    friend["nationality"] = row.get("nationality") or friend.get("nationality") or "US"
    return friend


def friend_id(db_id):
    return "p_" + str(db_id).replace("-", "")[:8]


def full_name(row):
    return f"{row['first_name']} {row['last_name']}"


def starting_potentials(ratings, pid, seed):
    rng = rng_for(seed, "start_potentials", pid)
    rated = [r for r in SKILLS if r in POTENTIAL_OF]
    key = set(sorted(rated, key=lambda r: (-ratings.get(r, 0), r))[:KEY_RATING_COUNT])
    return {POTENTIAL_OF[r]: ratings.get(r, 50) + (rng.randint(8, 16) if r in key else rng.randint(3, 10)) for r in rated}


def friend_from_row(row, seed="cv"):
    pid = friend_id(row["id"])
    ratings = {k: int(row["ratings"].get(k, 40)) for k in SKILLS}
    tendencies = {k: int(row["ratings"].get(k, DEFAULT_TENDENCY[k])) for k in TENDENCY_KEYS}
    return body_from_row({
        "id": pid, "db_id": row["id"], "name": full_name(row), "first": row["first_name"], "last": row["last_name"],
        "friend": True, "status": "pending", "level": "prep", "team": None, "age": 14, "class_year": 1,
        "pos": row["position"], "avatar": row.get("avatar") or {}, "height": row["height_in"], "weight": row["weight"], "jersey": row["jersey"],
        "ratings": ratings, "potentials": starting_potentials(ratings, pid, seed),
        "tendencies": dict(tendencies), "base_tendencies": dict(tendencies),
        "points": row.get("points", 0), "fans": row.get("fans") or 0, "morale": 50 if row.get("mood") is None else row["mood"],
        "hometown": row.get("hometown"), "history": [], "nodes": [], "week": {}, "sliders": {},
        "slot": None, "save": None, "last_focus": row.get("last_focus") or focus_for(row),
    }, row)


def sync_from_row(friend, row, week, season_sim_db_id=None, claimed_sim=None):
    friend["points"] = row.get("points", friend.get("points", 0))
    friend["fans"] = row.get("fans") if row.get("fans") is not None else friend.get("fans", 0)
    if row.get("mood") is not None and "morale" not in friend:
        friend["morale"] = row["mood"]
    if row.get("hometown") and not friend.get("hometown"):
        friend["hometown"] = row["hometown"]
    friend["nodes"] = list(row.get("nodes", []))
    friend["path"] = row.get("path")
    friend["specialty"] = row.get("specialty")
    if "pinned_trait" in row:
        friend["pinned_trait"] = row.get("pinned_trait")
    sliders = dict(row.get("sliders") or {})
    focus = challenge = None
    if week:
        focus, challenge = week.get("training_focus"), week.get("challenge_id")
        sliders.update(week.get("sliders") or {})
    friend["sliders"] = {k: int(v) for k, v in sliders.items()}
    if isinstance(row.get("slider_ranges"), dict):  # the row's ranges already count nodes bought since the last sim
        spans = {k: slider_range({"slider_ranges": row["slider_ranges"]}, k) for k in friend["sliders"]}
        friend["sliders"] = {k: int(clamp(v, spans[k].get("lo", -1), spans[k].get("hi", 1)))
                             for k, v in friend["sliders"].items()}
        friend["slider_ranges"] = {**(friend.get("slider_ranges") or {}), **{  # the games play these, not last sim's
            k: {"lo": int(s.get("lo", -1)), "hi": int(s.get("hi", 1))} for k, s in row["slider_ranges"].items()
            if isinstance(s, dict)}}
    friend["week"] = {"focus": focus, "challenge_pick": challenge}
    friend["college_pick"] = row.get("college_pick")
    friend["contract_pick"] = row.get("contract_pick")
    if not friend.get("last_focus"):
        friend["last_focus"] = row.get("last_focus") or focus_for(row)
    body_from_row(friend, row)
    # a draft call counts only for the sim it was made for; one with no sim is from before 2026-12-18 and is old
    friend["declare_early"] = bool(row.get("declare_early")) and row.get("declare_sim_id") is not None \
        and row.get("declare_sim_id") == claimed_sim
    friend["row_read"] = {"declare_early": bool(row.get("declare_early")), "sliders": dict(row.get("sliders") or {})}
    friend["summer_run"] = row.get("summer_run")
    if row.get("status") == "retired" and friend["status"] != "retired":
        friend["status"] = "retired"
    return friend


def player_ratings(friend):
    return {**friend["ratings"], **friend.get("tendencies", {})}


def player_update(friend, respec_until=None):
    ratings = player_ratings(friend)
    update = {"ratings": ratings, "ratings_prev": friend.get("ratings_last") or ratings, "public_id": friend["id"],
              "last_focus": friend.get("last_focus"), "declare_early": bool(friend.get("declare_early")),
              "level": friend["level"], "class_year": friend.get("class_year"), "team": friend.get("team"),
              "sliders": dict(friend.get("sliders", {})),
              "height_in": friend["height"], "fans": int(friend.get("fans", 0)), "mood": int(friend.get("morale", 50)),
              **({"start_boost": friend["start_boost"]} if friend.get("start_boost") else {})}
    if friend["status"] in ("active", "retired"):
        update["status"] = friend["status"]
    if friend.get("save") and friend["save"].get("fid") is not None:
        update["game_player_id"] = f"{friend['save']['league']}:{friend['save']['fid']}"
    if friend.get("respec_until"):
        update["respec_until"] = friend["respec_until"]
    if isinstance(friend.get("fan_split"), dict):
        update["fan_split"] = {k: int(friend["fan_split"].get(k, 0)) for k in ("home", "local", "national")}
    watch = friend.get("move_watch")
    if watch:
        update["move_eligible"] = bool(watch.get("eligible"))
        update["move_watch"] = {k: watch.get(k) for k in ("season", "buried", "need", "last", "rank", "mpg")}
    if isinstance(friend.get("owner_progress"), dict):
        update["owner_progress"] = friend["owner_progress"]
    return update


def ledger_row(db_id, entry):
    return {"player_id": db_id, "key": entry["key"], "reason": entry["reason"].split(":")[0], "delta": entry["amount"]}


def challenge_offer_rows(friend, challenges):
    specs = friend.get("challenge_specs", {})
    rows = []
    for cid in friend.get("challenge_offers", []):
        spec = specs.get(cid) or challenges[cid]
        rows.append({"player_id": friend["db_id"], "challenge_id": cid, "tier": spec["tier"],
                     "text": spec["text"], "stat_check": spec["stat_check"]})
    return rows


def challenge_result_row(friend, result, tier, points):
    return {"player_id": friend["db_id"], "challenge_id": result["challenge"], "tier": tier,
            "passed": bool(result["passed"]), "points": points if result["passed"] else 0,
            "detail": {"progress": result["progress"], "target": result["target"]}}


def card_gains(option):
    """Only the rating gains go out before a pick, so the page can say which ones would turn into mood."""
    ratings = (option.get("effects") or {}).get("ratings") or {}
    return {k: v for k, v in ratings.items() if isinstance(v, (int, float)) and v > 0}


def deal_row(friend, deal, filled, dealt_sim_id):
    return {"player_id": friend["db_id"], "card_id": deal["card_id"], "title": filled["title"], "body": filled["body"],
            "options": [{"id": o["id"], "label": o["label"], "effects": {"ratings": card_gains(o)}} for o in filled["options"]],
            "dealt_sim_id": dealt_sim_id, "deadline_seq": deal["deadline_sim_no"]}


def deal_result(deal, card, status):
    shown = (deal.get("filled") or {}).get("options") or (card or {}).get("options", [])
    option = next((o for o in shown if o["id"] == deal["answer"]), {})
    return {"status": status, "answer": deal["answer"], "label": option.get("label", ""),
            "text": option.get("result", ""), "lesson": option.get("lesson", ""),
            "effects": deal["applied"] if isinstance(deal.get("applied"), dict) else option.get("effects", {})}
