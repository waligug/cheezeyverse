STARTER_SHARE = 0.5
SIXTH_MAN_MPG = 20.0
SIXTH_MAN_RANK = 6


def role_of(gs, games, mpg, rank):
    if games and gs >= STARTER_SHARE * games:
        return "starter"
    if mpg >= SIXTH_MAN_MPG or (rank is not None and rank <= SIXTH_MAN_RANK and mpg > 0):
        return "sixth_man"
    return "bench"


ROLE_NAMES = {"starter": "Starter", "sixth_man": "6th man", "bench": "Bench"}
ROTATION_MPG = 14.0
BENCH_MPG = 6.0
TIER_NAMES = {"starter": "Starter", "sixth_man": "6th man", "rotation": "Rotation", "bench": "Bench", "deep_bench": "Deep bench"}


def tier_of(role, mpg):
    if role != "bench":
        return role
    if mpg >= ROTATION_MPG:
        return "rotation"
    return "bench" if mpg >= BENCH_MPG else "deep_bench"


def spot_of(rank, gp):
    if not rank or not gp:
        return None
    return f"No. {rank} in minutes"


def depth_info(gs, gp, games, mpg, rank):
    role = role_of(gs, games, mpg, rank)
    tier = tier_of(role, mpg)
    return {"role": role, "role_name": ROLE_NAMES[role], "tier": tier, "tier_name": TIER_NAMES[tier],
            "spot": spot_of(rank, gp), "gs": gs, "gp": gp,
            "team_games": games, "mpg": round(mpg, 1), "minutes_rank": rank}
