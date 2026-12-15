from __future__ import annotations

from datetime import datetime

from .links import CHEDDAR, Links, embed, team_color, team_name

STAT_ORDER = [("gp", "GP"), ("pts", "PTS"), ("reb", "REB"), ("ast", "AST"), ("stl", "STL"), ("blk", "BLK")]
RATING_ORDER = ["InsideScoring", "JumpShot", "3pShot", "Handling", "Passing", "Quickness",
                "PerimeterDefense", "Blocking", "DReb", "Strength"]


def stat_line(stats) -> str:
    if not isinstance(stats, dict):
        return "-"
    parts = [f"{label} {stats[key]}" for key, label in STAT_ORDER if key in stats]
    return "  ".join(parts) or "-"


def not_found(text: str) -> dict:
    return embed(description=text, color=CHEDDAR)


def player_embed(player: dict, links: Links, title_prefix: str = "") -> dict:
    team = player.get("team")
    pid = player.get("id", "")
    bio = [str(x) for x in (player.get("position"), player.get("level"), team_name(team)) if x]
    fields = [("Season", stat_line(player.get("season")), False), ("Career", stat_line(player.get("career")), False)]
    ratings = player.get("ratings") or {}
    if ratings:
        top = [f"{k} {ratings[k]}" for k in RATING_ORDER if k in ratings][:6]
        if top:
            fields.append(("Ratings", "  ".join(top), False))
    awards = player.get("awards") or []
    if awards:
        names = [a.get("name", a) if isinstance(a, dict) else a for a in awards[:6]]
        fields.append(("Awards", ", ".join(str(n) for n in names), False))
    return embed(
        title=f"{title_prefix}{player.get('name', 'Unknown')}",
        description=" | ".join(bio),
        color=team_color(team),
        url=links.player(pid),
        fields=fields,
        thumbnail=links.asset(player.get("avatar_png") or player.get("avatar")),
        footer="Cheezeyverse",
    )


def tree_embed(player: dict, links: Links) -> dict:
    history = player.get("path_history") or []
    lines = []
    for step in history[-8:]:
        if isinstance(step, dict):
            bits = [str(step[k]) for k in ("level", "path", "specialty", "node", "name") if step.get(k)]
            lines.append(" - ".join(bits))
        else:
            lines.append(str(step))
    return embed(
        title=f"{player.get('name', 'Unknown')}: build",
        description="\n".join(lines) or "No tree picks yet.",
        color=team_color(player.get("team")),
        url=links.tree(),
        footer="Full tree on the site",
    )


def standings_embed(league_name: str, key: str, data: dict, links: Links) -> dict:
    rows = data.get("teams") or data.get("rows") or []
    rows = sorted(rows, key=lambda r: (-(r.get("w") or 0), r.get("l") or 0))
    lines = []
    for i, r in enumerate(rows[:20], 1):
        streak = f"  {r['streak']}" if r.get("streak") else ""
        lines.append(f"`{i:>2}` {team_name(r)}  {r.get('w', 0)}-{r.get('l', 0)}{streak}")
    return embed(
        title=f"{league_name} standings",
        description="\n".join(lines) or "No games played yet.",
        url=links.league(key, "standings"),
        footer="Cheezeyverse",
    )


def leaders_embed(league_name: str, key: str, data: dict, links: Links) -> dict:
    cats = data.get("categories")
    if cats is None:
        cats = [{"name": k, "rows": v} for k, v in data.items() if isinstance(v, list)]
    fields = []
    for cat in cats[:6]:
        rows = cat.get("rows") or cat.get("leaders") or []
        text = "\n".join(
            f"{i}. {r.get('name', '?')} ({team_name(r.get('team'))}) {r.get('value', '')}"
            for i, r in enumerate(rows[:5], 1)
        )
        fields.append((cat.get("name") or cat.get("key") or "Leaders", text, False))
    return embed(title=f"{league_name} leaders", fields=fields, url=links.league(key, "leaders"), footer="Cheezeyverse")


def schedule_embed(league_name: str, key: str, data: dict, links: Links, team: str = "") -> dict:
    games = data.get("games") or []
    if team:
        t = team.lower()
        games = [g for g in games if t in team_name(g.get("home")).lower() or t in team_name(g.get("away")).lower()]
    upcoming = [g for g in games if not g.get("played") and g.get("home_score") is None]
    recent = [g for g in games if g not in upcoming]
    lines = [f"Next: {team_name(g.get('away'))} at {team_name(g.get('home'))} (day {g.get('day', '?')})" for g in upcoming[:6]]
    lines += [
        f"Final: {team_name(g.get('away'))} {g.get('away_score')} - {team_name(g.get('home'))} {g.get('home_score')}"
        for g in recent[-4:]
    ]
    return embed(title=f"{league_name} schedule", description="\n".join(lines) or "Nothing scheduled.",
                 url=links.league(key, "schedule"), footer="Cheezeyverse")


def draftboard_embed(data: dict, links: Links, limit: int = 15) -> dict:
    board = data.get("board") or data.get("big_board") or []
    lines = [f"`{r.get('rank', i):>2}` {r.get('name', '?')}  {r.get('pos', '')}  {r.get('from', '')}".rstrip()
             for i, r in enumerate(board[:limit], 1)]
    return embed(title="Draft board", description="\n".join(lines) or "The board is empty.",
                 url=links.draft(), footer="Cheezeyverse")


def sim_status_embed(text: str, ok: bool) -> dict:
    return embed(title="Sim control", description=f"```\n{text[-1800:] or '(no output)'}\n```",
                 color=0x57F287 if ok else 0xED4245)


def when(value) -> str:
    try:
        return datetime.fromisoformat(str(value)).strftime("%a %H:%M")
    except ValueError:
        return str(value)


def me_embed(player: dict, universe: dict, links: Links, others: list[dict] | None = None) -> dict:
    e = player_embed(player, links)
    if others:
        names = ", ".join(f"[{o.get('name', 'Player')}]({links.player(o['id'])})" for o in others if o.get("id"))
        e.setdefault("fields", []).append({"name": "Your other player" + ("s" if len(others) > 1 else ""), "value": names, "inline": False})
    if universe.get("next_sim_at"):
        e.setdefault("fields", []).append({"name": "Next sim", "value": when(universe["next_sim_at"]), "inline": False})
    return e
