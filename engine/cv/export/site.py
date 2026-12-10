from datetime import datetime, timezone
from pathlib import Path

from .build_gamelog import build_league_stats, game_logs
from .build_home import build_home
from .build_league import (build_awards, build_box, build_champions, build_leaders, build_schedule,
                           build_standings, build_transactions, game_id, last_played_day)
from .build_players import build_player, build_roster_lines, index_entry
from .build_records import build_records
from .context import build_context
from .idmap import IdMap
from .writer import read_json, write_json


def league_phase(source):
    played = [g for g in source.games if g["played"] and g["phase"] != "allstar"]
    if not played:
        return "preseason" if source.games else "offseason"
    last = max(played, key=lambda g: (g["date"], g["day"]))["phase"]
    unplayed = {g["phase"] for g in source.games if not g["played"]}
    if last == "playoffs":
        return "playoffs" if "playoffs" in unplayed else "offseason"
    if last == "regular" and "regular" not in unplayed:
        return "playoffs"
    return last


def build_universe(contexts, next_sim_at):
    season = max(c.season for c in contexts)
    lead = max(contexts, key=lambda c: last_played_day(c.source))
    return {"season": season, "day": last_played_day(lead.source), "phase": league_phase(lead.source),
            "next_sim_at": next_sim_at,
            "leagues": [{"key": c.key, "name": c.name, "teams": c.teams.all_teams()} for c in contexts]}


def write_league(ctx, out):
    base = Path(out) / "leagues" / ctx.key
    files = {"standings": build_standings(ctx), "schedule": build_schedule(ctx), "leaders": build_leaders(ctx),
             "rosters": build_roster_lines(ctx), "transactions": build_transactions(ctx), "awards": build_awards(ctx),
             "champions": build_champions(ctx), "stats": build_league_stats(ctx)}
    written = sum(write_json(base / f"{name}.json", data) for name, data in files.items())
    for game in ctx.source.games:
        box = build_box(ctx, game) if game["box"] else None
        if box:
            written += write_json(base / "games" / f"{game_id(ctx, game)}.json", box)
    return written


def write_players(ctx, out):
    entries = []
    logs = game_logs(ctx)
    for fbpb_id in sorted(ctx.notable):
        if fbpb_id not in ctx.players:
            continue
        pid = ctx.player_id(fbpb_id, ctx.players[fbpb_id][0]["name"])
        path = Path(out) / "players" / f"{pid}.json"
        player = build_player(ctx, fbpb_id, read_json(path), logs.get(fbpb_id))
        write_json(path, player)
        entries.append(index_entry(player))
    return entries


def export_site(sources, out_dir, state_dir, teams=None, friends=None, codec=None, next_sim_at=None, ran_at=None):
    """Write the site JSON for FBPB3 HTML sources (LeagueSource list). `teams` maps league key to team dicts,
    `friends` maps "league:fbpb_id" to {"avatar", "bio"}, `codec` maps league key to cv.codec.snapshot()."""
    out = Path(out_dir)
    idmap = IdMap(Path(state_dir) / "player_ids.json")
    contexts = [build_context(s, idmap, (teams or {}).get(s.key), friends, (codec or {}).get(s.key)) for s in sources]
    written, index = 0, []
    for ctx in contexts:
        written += write_league(ctx, out)
        index += write_players(ctx, out)
    universe = build_universe(contexts, next_sim_at)
    ran_at = ran_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    written += write_json(out / "universe.json", universe)
    written += write_json(out / "players" / "index.json", {"players": index})
    written += write_json(out / "home.json", build_home(contexts, universe["season"], universe["day"], ran_at))
    written += write_json(out / "records.json", build_records(contexts, read_json(out / "records.json")))
    idmap.save()
    return {"files_written": written, "players": len(index), "leagues": [c.key for c in contexts]}
