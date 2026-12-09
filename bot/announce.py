from __future__ import annotations

from .config import Config
from .draftq import DraftQueue, Post
from .links import CHEDDAR, Links, color_value, embed, team_color, team_name
from .mapping import Mapping
from .templates import TemplateBook

RED = 0xED4245
GREEN = 0x57F287


def _num(value) -> str:
    return "" if value is None else str(value)


class Announcer:
    def __init__(self, cfg: Config, book: TemplateBook, mapping: Mapping, links: Links, queue: DraftQueue):
        self.cfg = cfg
        self.book = book
        self.mapping = mapping
        self.links = links
        self.queue = queue

    def handle(self, event: dict) -> list[Post]:
        handler = getattr(self, f"on_{event.get('type')}", None)
        if handler is None:
            return []
        payload = event.get("payload") or {}
        return handler(payload, event) or []

    def friend(self, payload: dict) -> tuple[str, int | None]:
        pid = payload.get("player_id") or ""
        return pid, self.mapping.discord_for(pid) if pid else None

    def ping(self, situation: str, payload: dict) -> tuple[str, list[int]]:
        _, did = self.friend(payload)
        if did is None:
            return "", []
        text = self.book.pick("ping", situation, name=payload.get("name", ""), award=payload.get("award", ""),
                              team=team_name(payload.get("team")), school=payload.get("school", ""))
        return f"<@{did}> {text}".strip(), [did]

    def on_sim_started(self, p, ev):
        return [Post("ops", f"Sim {p.get('sim_id', ev['id'])} started ({p.get('kind', 'regular')}).")]

    def on_sim_finished(self, p, ev):
        secs = p.get("duration_s")
        took = f" in {int(secs // 60)}m {int(secs % 60)}s" if isinstance(secs, (int, float)) else ""
        return [Post("ops", f"Sim {p.get('sim_id', ev['id'])} finished{took}.")]

    def on_sim_failed(self, p, ev):
        boss = f"<@{self.cfg.commissioner_id}> " if self.cfg.commissioner_id else ""
        body = embed(title="Sim failed", description=str(p.get("error", "unknown error"))[:1500], color=RED,
                     fields=[("Step", p.get("step", "?"), True), ("Sim", p.get("sim_id", ev["id"]), True)])
        return [Post("ops", f"{boss}the sim broke.", body, [self.cfg.commissioner_id] if boss else [])]

    def on_recap(self, p, ev):
        friends = p.get("friends") or []
        headline = p.get("headline", "")
        text = self.book.pick("recap", "friends" if friends else "default", headline=headline,
                              day=_num(p.get("day")), season=_num(p.get("season")),
                              name=(friends[0].get("name") if friends else ""))
        fields = []
        if friends:
            fields.append(("Our guys", "\n".join(
                f"[{f.get('name', '?')}]({self.links.player(f.get('player_id', ''))}) ({team_name(f.get('team'))}): {f.get('line', '')}"
                for f in friends[:10]), False))
        for lg in (p.get("leagues") or [])[:3]:
            top = "\n".join(f"{t.get('name', '?')} ({team_name(t.get('team'))}): {t.get('line', '')}" for t in (lg.get("top") or [])[:3])
            if top:
                fields.append((lg.get("name") or lg.get("key", "League"), top, False))
        title = f"Sim {p.get('day', '')} recap".replace("  ", " ")
        if p.get("season"):
            title += f" (season {p['season']})"
        body = embed(title=title, description=text, color=CHEDDAR, fields=fields, url=self.links.page(), footer="Cheezeyverse")
        ids = [d for f in friends if (d := self.mapping.discord_for(f.get("player_id", ""))) is not None]
        return [Post("daily", embed=body, mention_ids=ids)]

    def on_milestone(self, p, ev):
        kind = p.get("kind", "default")
        text = p.get("text") or self.book.pick(
            "milestone", kind, name=p.get("name", ""), team=team_name(p.get("team")), stat=p.get("stat", ""),
            value=_num(p.get("value")), text=p.get("text", ""))
        pid, _ = self.friend(p)
        body = embed(title=p.get("title") or kind.replace("_", " ").title(), description=text,
                     color=team_color(p.get("team"), CHEDDAR), url=self.links.player(pid) if pid else "",
                     thumbnail=self.links.asset(p.get("avatar")), footer="Milestones")
        content, ids = self.ping("career_high" if kind == "career_high" else "award" if kind == "award" else "default", p)
        return [Post("milestones", content, body, ids)]

    def on_award(self, p, ev):
        pid, _ = self.friend(p)
        text = self.book.pick("milestone", "award", name=p.get("name", ""), award=p.get("award", ""),
                              team=team_name(p.get("team")), season=_num(p.get("season")))
        body = embed(title=p.get("award", "Award"), description=text, color=team_color(p.get("team")),
                     url=self.links.player(pid) if pid else "", thumbnail=self.links.asset(p.get("avatar")),
                     footer=f"{p.get('league', '')} {p.get('season', '')}".strip())
        content, ids = self.ping("award", p)
        return [Post("milestones", content, body, ids)]

    def on_card_dealt(self, p, ev):
        content, ids = self.ping("card_dealt", p)
        if not ids:
            return []
        body = embed(title=p.get("title", "A choice card is waiting"), url=self.links.page("me.html"),
                     description="Pick before the next sim.")
        return [Post("daily", content, body, ids)]

    def on_challenge_result(self, p, ev):
        if not p.get("passed", True):
            return []
        content, ids = self.ping("challenge_done", p)
        if not ids:
            return []
        body = embed(title="Challenge done", description=f"{p.get('challenge', '')} ({p.get('tier', '')}): +{p.get('points', 0)} points".strip(),
                     url=self.links.player(p.get("player_id", "")))
        return [Post("daily", content, body, ids)]

    def on_signing_day_start(self, p, ev):
        body = embed(title="Signing day", description=f"{p.get('count', 'A lot of')} recruits are picking schools today.",
                     url=self.links.draft(), footer="Cheezeyverse")
        return [Post("draft", embed=body)]

    def on_signing(self, p, ev):
        pid, did = self.friend(p)
        situation = "friend" if did else "default"
        text = self.book.pick("signing", situation, name=p.get("name", ""), school=p.get("school", ""),
                              team=team_name(p.get("team")), pos=p.get("pos", ""))
        content, ids = self.ping("signed", p)
        body = embed(title=f"{p.get('name', '?')} signs with {p.get('school', '?')}" if did else "", description=text,
                     color=team_color(p.get("team"), color_value(p.get('team_color'))), url=self.links.player(pid) if pid else "",
                     thumbnail=self.links.asset(p.get("avatar")) if did else "")
        return [Post("draft", content, body, ids)]

    def on_draft_start(self, p, ev):
        body = embed(title=f"{p.get('league', '')} draft night".strip(),
                     description=f"{p.get('picks_total', '')} picks, one about every {int(self.queue.interval)} seconds.",
                     url=self.links.draft(), footer="Cheezeyverse")
        self.queue.push(Post("draft", "Draft night is starting.", body))
        return []

    def on_draft_pick(self, p, ev):
        pid, did = self.friend(p)
        team = p.get("team")
        pick = p.get("pick")
        situation = "friend" if did else "first_overall" if pick == 1 else "default"
        text = self.book.pick("draft_pick", situation, name=p.get("name", ""), pick=_num(pick), round=_num(p.get("round")),
                              team=team_name(team), pos=p.get("pos", ""), school=p.get("school", ""), line=p.get("line", ""))
        color = team_color(team, color_value(p.get('team_color')))
        if did:
            content, ids = self.ping("drafted", p)
            fields = [("Team", team_name(team), True), ("Pos", p.get("pos", "-"), True), ("From", p.get("school", "-"), True)]
            if p.get("line"):
                fields.append(("Last season", p["line"], False))
            body = embed(title=f"PICK #{pick}: {p.get('name', '?')}", description=text, color=color,
                         url=self.links.player(pid), fields=fields, image=self.links.asset(p.get("avatar")),
                         footer=f"Round {p.get('round', '')}".strip())
            self.queue.push(Post("draft", content, body, ids))
        else:
            body = embed(description=f"**#{pick}** {text}", color=color)
            self.queue.push(Post("draft", embed=body))
        return []

    def on_draft_end(self, p, ev):
        body = embed(title="Draft complete", description="That is the draft. Full results on the site.",
                     url=self.links.draft(), color=GREEN)
        self.queue.push(Post("draft", embed=body))
        return []
