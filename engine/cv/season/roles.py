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


def spot_of(rank, gp):
    if not rank or not gp:
        return None
    return f"No. {rank} in minutes"


def depth_info(gs, gp, games, mpg, rank):
    role = role_of(gs, games, mpg, rank)
    return {"role": role, "role_name": ROLE_NAMES[role], "spot": spot_of(rank, gp), "gs": gs, "gp": gp,
            "team_games": games, "mpg": round(mpg, 1), "minutes_rank": rank}
