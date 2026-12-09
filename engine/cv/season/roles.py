STARTER_SHARE = 0.5
SIXTH_MAN_MPG = 20.0
SIXTH_MAN_RANK = 6


def role_of(gs, games, mpg, rank):
    if games and gs >= STARTER_SHARE * games:
        return "starter"
    if mpg >= SIXTH_MAN_MPG or (rank is not None and rank <= SIXTH_MAN_RANK and mpg > 0):
        return "sixth_man"
    return "bench"


def depth_info(gs, gp, games, mpg, rank):
    return {"role": role_of(gs, games, mpg, rank), "gs": gs, "gp": gp, "team_games": games,
            "mpg": round(mpg, 1), "minutes_rank": rank}
