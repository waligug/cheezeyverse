"""The new-player card: an NBA 2K style Discord embed for a freshly made player.

Everything on it is something the creator chose on the join page (position, height, dream height,
build, weight, jersey, country, archetype, play style), plus the three NBA players the ratings look
most like and the pixel portrait, rendered to PNG by tools/v2/avatar_png.mjs (the site's own
renderer) and attached to the message as portrait.png.

Labels come from game/*.json, the same files the join page reads, so the card says "Lets it fly"
where the page did. Country lines come from content/country_sayings.json.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
from pathlib import Path

from commissioner import archetypes

from .links import CHEDDAR, embed

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / "game"
SAYINGS = ROOT / "content" / "country_sayings.json"
AVATAR_TOOL = ROOT / "tools" / "v2" / "avatar_png.mjs"
PORTRAIT_NAME = "portrait.png"
GROWTH = {"giants": "giant genes", "short": "short family"}

_cache: dict[str, object] = {}


def _json(path: Path, default):
    key = str(path)
    if key not in _cache:
        try:
            _cache[key] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _cache[key] = default
    return _cache[key]


def _by_id(items) -> dict:
    return {i["id"]: i for i in items or [] if isinstance(i, dict) and "id" in i}


def height(inches) -> str:
    try:
        n = int(inches)
    except (TypeError, ValueError):
        return ""
    return f"{n // 12}'{n % 12}\"" if n > 0 else ""


def comps(ratings, position, count=3, pool=None) -> list[dict]:
    """The NBA players this ratings sheet most plays like, at his position first."""
    pool = archetypes.players() if pool is None else pool
    same = [p for p in pool if p.get("pos") == position] or pool
    return archetypes.most_like(ratings or {}, count, pool=same)


def join_names(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def country(code) -> dict:
    code = str(code or "").upper()
    for c in _json(GAME / "countries.json", []):
        if isinstance(c, dict) and c.get("code") == code:
            return c
    return {}


def saying(code, rng: random.Random | None = None) -> str:
    """A short line about where he is from. "" when no country was picked."""
    place = country(code)
    if not place:
        return ""
    data = _json(SAYINGS, {})
    lines = (data.get("countries") or {}).get(place["code"]) or data.get("default") or ["Straight out of {country}."]
    text = (rng or random).choice(lines)
    return text.format(country=place.get("name", ""), flag=place.get("flag", ""))


def archetype_title(primary, secondary) -> tuple[str, str]:
    data = _json(GAME / "archetypes.json", {})
    known = _by_id(data.get("archetypes"))

    def name(a):
        return known.get(a, {}).get("name") or str(a).replace("_", " ").title() if a else ""
    title = name(primary)
    if secondary and title:
        title = f"{title} {(data.get('hybrid') or {}).get('joiner') or 'with a side of'} {name(secondary)}"
    return title, known.get(primary, {}).get("blurb", "")


def play_style(sliders) -> str:
    labels = _by_id(_json(GAME / "creator.json", {}).get("sliders"))
    out = []
    for key, value in (sliders or {}).items():
        s = labels.get(key)
        if not s or not isinstance(value, (int, float)) or value == 0:
            continue
        out.append(f"{s['label']}: {s['high'] if value > 0 else s['low']}")
    return "\n".join(out)


def best_ratings(ratings, count=3) -> str:
    labels = {r["id"]: r["label"] for r in _json(GAME / "creator.json", {}).get("ratings") or []}
    top = sorted(((v, k) for k, v in (ratings or {}).items() if k in labels and isinstance(v, (int, float))),
                 key=lambda vk: -vk[0])[:count]
    return " · ".join(f"{labels[k]} **{v}**" for v, k in top)


def build_card(row: dict, matches: list[dict], mention: str = "", rng: random.Random | None = None,
               portrait: bool = False) -> dict:
    creator = _json(GAME / "creator.json", {})
    positions = _by_id(creator.get("positions"))
    builds = _by_id(creator.get("builds"))
    name = f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip() or "New player"
    pos = row.get("position") or ""
    arch, blurb = archetype_title(row.get("archetype"), row.get("archetype2"))
    place = country(row.get("nationality"))
    line = saying(row.get("nationality"), rng)

    tall = height(row.get("height_in"))
    dream = height(row.get("height_target"))
    if dream and dream != tall:
        growth = GROWTH.get(row.get("growth") or "")
        tall += f"\nDreams of {dream}" + (f" ({growth})" if growth else "")
    body = " · ".join(x for x in (f"{row['weight']} lb" if row.get("weight") else "",
                                  builds.get(row.get("build"), {}).get("name", "")) if x)

    desc = []
    if arch:
        desc.append(f"**{arch}**" + (f"\n{blurb}" if blurb else ""))
    if line:
        desc.append(f"{place.get('flag', '')} *{line}*".strip())

    fields = [
        ("Position", f"{positions.get(pos, {}).get('name', pos)} ({pos})" if pos else "", True),
        ("Height", tall, True),
        ("Body", body, True),
        ("From", f"{place.get('flag', '')} {place.get('name', '')}".strip(), True),
        ("Jersey", f"#{row['jersey']}" if row.get("jersey") is not None else "", True),
        ("Made by", mention, True),
    ]
    fields = [f for f in fields if f[1]]
    if matches:
        medals = ["🥇", "🥈", "🥉"]
        fields.append(("Plays like", "\n".join(
            f"{medals[i] if i < 3 else '•'} **{m['name']}** · {round(m['score'] * 100)}% match"
            for i, m in enumerate(matches)), False))
    style = play_style(row.get("sliders"))
    if style:
        fields.append(("Game", style, True))
    top = best_ratings(row.get("ratings"))
    if top:
        fields.append(("Best tools", top, True))

    card = embed(title=f"{name}  #{row['jersey']}" if row.get("jersey") is not None else name,
                 description="\n\n".join(desc), color=CHEDDAR, fields=fields,
                 footer="New to the Cheezeyverse · prep prospect", author="🧀 NEW PLAYER",
                 image=f"attachment://{PORTRAIT_NAME}" if portrait else "")
    if row.get("created_at"):
        card["timestamp"] = str(row["created_at"])
    return card


def render_portrait(avatar, out: Path, node: str = "node", scale: int = 4) -> bool:
    """Draw the avatar with the site's renderer. False (and no file) when anything goes wrong."""
    if not isinstance(avatar, dict) or not avatar or not AVATAR_TOOL.is_file():
        return False
    out.parent.mkdir(parents=True, exist_ok=True)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        done = subprocess.run([node, str(AVATAR_TOOL), str(out), "--crop", "full", "--scale", str(scale),
                               "--bg", "#cfe8fb"], input=json.dumps(avatar), text=True, capture_output=True,
                              timeout=30, cwd=str(ROOT), creationflags=flags)
    except (OSError, subprocess.SubprocessError):
        return False
    if done.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        out.unlink(missing_ok=True)
        return False
    return True
