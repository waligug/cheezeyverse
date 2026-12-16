from __future__ import annotations

from .config import Config
from .draftq import DraftQueue, Post
from .fan_events import FanEvents
from .links import CHEDDAR, Links, color_value, embed, team_color, team_name
from .mapping import Mapping
from .templates import TemplateBook

RED = 0xED4245
GREEN = 0x57F287


def _num(value) -> str:
    return "" if value is None else str(value)


def scalars(payload: dict) -> dict:
    return {k: _num(v) for k, v in payload.items() if isinstance(v, (str, int, float)) and not isinstance(v, bool)}


def pick_situation(pick, rnd, rank) -> str:
    if isinstance(pick, int) and isinstance(rank, int):
        if pick - rank >= 8:
            return "slide"
        if rank - pick >= 8:
            return "reach"
    if pick == 1:
        return "first_overall"
    if not isinstance(pick, int):
        return "default"
    if rnd and rnd >= 2:
        return "second_round"
    return "top_five" if pick <= 5 else "lottery" if pick <= 14 else "late_first"


class Announcer(FanEvents):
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
        fields = dict(scalars(payload), team=team_name(payload.get("team")))
        text = self.book.pick("ping", situation, **fields)
        return f"<@{did}> {text}".strip(), [did]

    def on_sim_started(self, p, ev):
        return [Post("ops", f"Sim {p.get('sim_id', ev['id'])} started ({p.get('kind', 'regular')}).")]

    def on_sim_finished(self, p, ev):
        secs = p.get("duration_s")
        took = f" in {int(secs // 60)}m {int(secs % 60)}s" if isinstance(secs, (int, float)) else ""
        return [Post("ops", f"Sim {p.get('sim_id', ev['id'])} finished{took}.")]

    def on_sim_failed(self, p, ev):
        boss = f"<@{self.cfg.commissioner_id}> " if self.cfg.commissioner_id else ""
        fields = [("Step", p.get("step", "?"), True), ("Sim", p.get("sim_id", ev["id"]), True)]
        if p.get("name"):
            fields.append(("Player", p["name"], True))
        if p.get("league"):
            fields.append(("League", p["league"], True))
        body = embed(title="Sim failed", description=str(p.get("error", "unknown error"))[:1500], color=RED, fields=fields)
        return [Post("ops", f"{boss}the sim broke.", body, [self.cfg.commissioner_id] if boss else [])]

    def on_recap(self, p, ev):
        friends = p.get("friends") or []
        headline = p.get("headline", "")
        text = self.book.pick("recap", "headline" if headline else "default", headline=headline,
                              day=_num(p.get("day")), season=_num(p.get("season")),
                              name=(friends[0].get("name") if friends else ""))
        fields = []
        if friends:
            fields.append(("Our guys", "\n".join(
                f"[{f.get('name', '?')}]({self.links.player(f.get('player_id', ''))}) ({team_name(f.get('team'))}): {f.get('line', '')}"
                + (f"\n{f['blurb']}" if f.get("blurb") else "")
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
        text = p.get("text") or self.book.pick("milestone", kind, **dict(scalars(p), team=team_name(p.get("team"))))
        pid, _ = self.friend(p)
        body = embed(title=p.get("title") or kind.replace("_", " ").title(), description=text,
                     color=team_color(p.get("team"), CHEDDAR), url=self.links.player(pid) if pid else "",
                     thumbnail=self.links.asset(p.get("avatar")), footer="Milestones")
        content, ids = self.ping(kind if kind in ("career_high", "award") else "default", p)
        return [Post("milestones", content, body, ids)]

    def on_award(self, p, ev):
        pid, _ = self.friend(p)
        text = self.book.pick("milestone", "award", **dict(scalars(p), team=team_name(p.get("team"))))
        body = embed(title=p.get("award", "Award"), description=text, color=team_color(p.get("team")),
                     url=self.links.player(pid) if pid else "", thumbnail=self.links.asset(p.get("avatar")),
                     footer=f"{p.get('league', '')} {p.get('season', '')}".strip())
        content, ids = self.ping("award", p)
        return [Post("milestones", content, body, ids)]

    def on_audit(self, p, ev):
        problems = [str(x) for x in (p.get("problems") or [])][:15]
        if not problems:
            return []
        body = embed(title="Sanity check", description="\n".join(f"- {x}" for x in problems)[:1500], color=RED,
                     footer=str(p.get("sim_id", "")))
        return [Post("ops", "The numbers look off after the last sim.", body)]

    def on_highlight(self, p, ev):
        kind = p.get("kind", "default")
        fields = dict(scalars(p), team=team_name(p.get("team")), opp=team_name(p.get("opp")) if p.get("opp") else "")
        text = self.book.pick("highlight", kind, **fields)
        pid, _ = self.friend(p)
        body = embed(title=p.get("title") or kind.replace("_", " ").title(), description=text,
                     color=team_color(p.get("team"), CHEDDAR), url=self.links.player(pid) if pid else "",
                     thumbnail=self.links.asset(p.get("avatar")), footer=f"{p.get('league', '')} highlights".strip())
        content, ids = self.ping("highlight", p) if kind in ("clutch", "triple_double", "big_night") else ("", [])
        return [Post("milestones", content, body, ids)]

    def on_card_dealt(self, p, ev):
        content, ids = self.ping("card_waiting", p)
        if not ids:
            return []
        body = embed(title=p.get("title", "A choice card is waiting"), url=self.links.page("me.html"),
                     description="Pick before the next sim.")
        return [Post("daily", content, body, ids)]

    def on_trait_earned(self, p, ev):
        title = f"{p.get('tier', '')} {p.get('trait', 'Trait')}".strip()
        content, ids = self.ping("trait_earned", dict(p, award=title, value=p.get("count", 0), stat=p.get("what", "")))
        if not ids:
            return []
        body = embed(title=title, url=self.links.page("me.html"),
                     description=f"Earned with {p.get('count', 0)} {p.get('what', '')}.".replace(" .", "."))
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

    MOVE_WORDS = {"transfer": "a transfer", "portal": "the transfer portal", "trade": "a trade"}
    DENIED = {"no_offers": "Nobody had a spot where he would play more.", "no_deal": "No team made a deal this time.",
              "no_fit": "The deal fell apart. The money or the roster did not work.",
              "no_pick": "He never picked a team, so he stays.", "no_seat": "Every team he liked filled up first.",
              "too_late": "He asked too late for offers this year.", "moved_on": "He already moved on."}

    def on_move_request(self, p, ev):
        content, ids = self.ping("move_request", p)
        body = embed(title=f"{p.get('name', '?')} wants out", url=self.links.page("me.html"),
                     description=f"He asked for {self.MOVE_WORDS.get(p.get('kind'), 'a move')} from {team_name(p.get('team'))}. "
                                 "It plays out in the offseason.", color=team_color(p.get("team"), CHEDDAR))
        return [Post("daily", content, body, ids)]

    def on_transfer_offers(self, p, ev):
        content, ids = self.ping("transfer_offers", p)
        teams = ", ".join(str(t) for t in (p.get("teams") or [])[:3])
        body = embed(title="Offers are in", url=self.links.page("me.html"),
                     description=(f"Interested: {teams}." if teams else "Some teams are interested.")
                     + (" He can rank them." if p.get("kind") == "trade" else " Pick one before the offseason sim."))
        return [Post("daily", content, body, ids)]

    def _moved(self, p, title, text):
        pid, _ = self.friend(p)
        content, ids = self.ping("moved", p)
        depth = p.get("would_be")
        tail = f" Projected No. {depth} on the depth chart." if isinstance(depth, int) else ""
        body = embed(title=title, description=text + tail + " The minutes are his to earn.",
                     color=team_color(p.get("team"), CHEDDAR), url=self.links.player(pid) if pid else "",
                     thumbnail=self.links.asset(p.get("avatar")), footer="Moves")
        return [Post("milestones", content, body, ids)]

    def on_transfer(self, p, ev):
        return self._moved(p, f"{p.get('name', '?')} transfers",
                           f"{p.get('name', '?')} leaves {team_name(p.get('from_team'))} for {team_name(p.get('team'))}.")

    def on_trade(self, p, ev):
        partner = f" for {p['partner']}" if p.get("partner") else ""
        return self._moved(p, f"{p.get('name', '?')} traded",
                           f"{team_name(p.get('from_team'))} send {p.get('name', '?')} to {team_name(p.get('team'))}{partner}.")

    def on_move_denied(self, p, ev):
        content, ids = self.ping("move_denied", p)
        if not ids:
            return []
        body = embed(title="No move this time", description=self.DENIED.get(p.get("reason"), "He stays where he is."),
                     url=self.links.page("me.html"))
        return [Post("daily", content, body, ids)]

    def on_signing_day_start(self, p, ev):
        body = embed(title="Signing day", description=f"{p.get('count', 'A lot of')} recruits are picking schools today.",
                     url=self.links.draft(), footer="Cheezeyverse")
        return [Post("draft", embed=body)]

    def on_signing(self, p, ev):
        pid, did = self.friend(p)
        rank = p.get("rank")
        situation = p.get("situation") or ("top_recruit" if isinstance(rank, int) and rank <= 3 else
                                           "hometown" if p.get("hometown") else "default")
        text = self.book.pick("signing", situation, **dict(scalars(p), team=team_name(p.get("team")),
                                                            from_team=team_name(p.get("from_team"))))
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
        situation = pick_situation(pick, p.get("round"), p.get("rank"))
        text = self.book.pick("draft_pick", situation, **dict(scalars(p), team=team_name(team)))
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
