FLAT_PAY = 10
BONUS_CAP = 10
BONUSES = (("player_of_week", 4), ("triple_double", 5), ("double_double", 2), ("career_high_points", 2))
CHALLENGE_PAY = {"easy": 3, "medium": 6, "hard": 10}
COUNTING = ("pts", "reb", "ast", "stl", "blk")


def is_double_double(line):
    return sum(1 for k in COUNTING if line.get(k, 0) >= 10) >= 2


def is_triple_double(line):
    return sum(1 for k in COUNTING if line.get(k, 0) >= 10) >= 3


def summarize(lines, flags=None):
    flags = flags or {}
    best_pts = max((l.get("pts", 0) for l in lines), default=0)
    return {
        "games": len(lines),
        "triple_double": any(is_triple_double(l) for l in lines),
        "double_double": any(is_double_double(l) for l in lines),
        "career_high_points": best_pts > flags.get("career_high", 10 ** 9) and best_pts > 0,
        "player_of_week": bool(flags.get("player_of_week")),
    }


def key_for(sim_id, player_id, reason):
    return f"{sim_id}:{player_id}:{reason}"


def make_entry(sim_id, player_id, reason, amount):
    return {"key": key_for(sim_id, player_id, reason), "sim_id": sim_id,
            "player_id": player_id, "reason": reason, "amount": amount}


def sim_pay(sim_id, player_id, summary, extra_flat=0):
    entries = [make_entry(sim_id, player_id, "sim_pay", FLAT_PAY + extra_flat)]
    if summary["games"] <= 0:
        return entries
    room = BONUS_CAP
    achieved = {name for name, _ in BONUSES if summary.get(name)}
    if "triple_double" in achieved:
        achieved.discard("double_double")
    for name, amount in BONUSES:
        if name not in achieved or room <= 0:
            continue
        paid = min(amount, room)
        room -= paid
        entries.append(make_entry(sim_id, player_id, name, paid))
    return entries


def challenge_entry(sim_id, player_id, challenge_id, tier):
    return make_entry(sim_id, player_id, f"challenge:{challenge_id}", CHALLENGE_PAY[tier])


def post(holder, entries):
    ledger = holder.setdefault("ledger", {})
    fresh = []
    for item in entries:
        if item["key"] in ledger:
            continue
        ledger[item["key"]] = item
        player = holder.get("players", {}).get(item["player_id"])
        if player is not None:
            player["points"] = player.get("points", 0) + item["amount"]
        fresh.append(item)
    return fresh


PAYOUT_ONLY = ("card", "summer", "coach_ask")


def refused(entry):
    """Cards, summers and coach asks only ever pay. A negative one would make the live ledger stop the whole sync."""
    amount = entry.get("amount")
    return str(entry.get("reason", "")).split(":")[0] in PAYOUT_ONLY and \
        (not isinstance(amount, (int, float)) or amount < 0)


def balance(holder, player_id):
    return sum(e["amount"] for e in holder.get("ledger", {}).values() if e["player_id"] == player_id)
