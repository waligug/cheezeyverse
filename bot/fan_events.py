from __future__ import annotations

from urllib.parse import quote

from .draftq import Post
from .links import CHEDDAR, embed

GOLD = 0xF5A623


class FanEvents:
    """Fans v2 posts: a fan milestone and a brand deal. Mixed into Announcer."""

    def fan_page(self, pid: str) -> str:
        return self.links.page("fans.html", f"player={quote(str(pid))}") if pid else ""

    def _fan_ping(self, p: dict, text: str) -> tuple[str, list[int]]:
        _, did = self.friend(p)
        return (f"<@{did}> {text}", [did]) if did is not None else ("", [])

    def on_fan_milestone(self, p, ev):
        pid = p.get("player_id") or ""
        fans = p.get("fans")
        count = f"{fans:,}" if isinstance(fans, int) else str(fans or "")
        text = p.get("text") or f"{p.get('name', '?')} passes {count} fans."
        body = embed(title=f"{count} fans", description=text, color=CHEDDAR, url=self.fan_page(pid),
                     footer=f"{str(p.get('level') or '').title()} fans".strip())
        content, ids = self._fan_ping(p, "your fan count just hit a new mark.")
        return [Post("milestones", content, body, ids)]

    def on_brand_deal_signed(self, p, ev):
        pid = p.get("player_id") or ""
        brand = p.get("brand") or "a sponsor"
        text = p.get("text") or f"{p.get('name', '?')} signs with {brand}."
        sims = p.get("sims")
        fields = [("Pays", f"{p.get('pay', '?')} points a sim", True)]
        if sims:
            fields.append(("Length", f"{sims} sims", True))
        body = embed(title=f"New sponsor: {brand}", description=text, color=GOLD, url=self.fan_page(pid), fields=fields)
        content, ids = self._fan_ping(p, f"the {brand} money is in.")
        return [Post("milestones", content, body, ids)]
