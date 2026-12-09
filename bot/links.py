from __future__ import annotations

from urllib.parse import quote

CHEDDAR = 0xF5A623


def color_value(value, default: int = CHEDDAR) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip().lstrip("#")
        try:
            return int(text, 16) if len(text) == 6 else default
        except ValueError:
            return default
    return default


def team_name(team) -> str:
    if isinstance(team, dict):
        return str(team.get("name") or team.get("abbr") or "")
    return str(team or "")


def team_color(team, default: int = CHEDDAR) -> int:
    return color_value(team.get("color"), default) if isinstance(team, dict) else default


class Links:
    def __init__(self, site_url: str):
        self.site = site_url.rstrip("/")

    def page(self, name: str = "", query: str = "") -> str:
        if not self.site:
            return ""
        url = f"{self.site}/{name}" if name else f"{self.site}/"
        return f"{url}?{query}" if query else url

    def player(self, player_id: str) -> str:
        return self.page("player.html", f"id={quote(str(player_id))}")

    def league(self, key: str, view: str = "standings") -> str:
        return self.page("league.html", f"league={quote(key)}&view={view}")

    def draft(self) -> str:
        return self.page("draft.html")

    def tree(self) -> str:
        return self.page("tree.html")

    def asset(self, value) -> str:
        if not value or not isinstance(value, str):
            return ""
        if value.startswith("http"):
            return value if value.lower().split("?")[0].endswith(".png") else ""
        if value.lower().endswith(".png") and self.site:
            return f"{self.site}/{value.lstrip('/')}"
        return ""


def embed(title="", description="", color=CHEDDAR, url="", fields=None, footer="", thumbnail="", image="", author="") -> dict:
    out: dict = {"color": color}
    if title:
        out["title"] = title[:256]
    if description:
        out["description"] = description[:4000]
    if url:
        out["url"] = url
    if fields:
        out["fields"] = [
            {"name": str(n)[:256], "value": (str(v) or "-")[:1024], "inline": bool(i)}
            for n, v, i in fields
        ][:25]
    if footer:
        out["footer"] = {"text": footer[:2000]}
    if thumbnail:
        out["thumbnail"] = {"url": thumbnail}
    if image:
        out["image"] = {"url": image}
    if author:
        out["author"] = {"name": author[:256]}
    return out
