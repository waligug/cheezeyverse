from .constants import POSITIONS, POTENTIALS, RATINGS


def snapshot(league):
    """Plain dicts for the exporter: every player the codec can see, plus roster membership by team."""
    players = []
    for p in league.players:
        v = p.values
        players.append({
            "codec_id": p.id, "name": p.name, "first": p.first, "last": p.last, "dob": p.dob,
            "team": v["Team"], "position": POSITIONS.get(v["Position"], ""),
            "height": v["Height"], "weight": v["Weight"], "exp": v["Exp"], "inactive": v["Inactive"],
            "ratings": {k: v[k] for k in RATINGS}, "potentials": {k: v[k] for k in POTENTIALS},
            "contract": list(p.contract), "archive": league.archive_rows(p),
        })
    return {"players": players, "season_day": league.season_day()}
