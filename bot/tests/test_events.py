import json
import tempfile
from pathlib import Path

import _common as c
from bot.announce import Announcer
from bot.draftq import DraftQueue
from bot.events import EventFeed
from bot.links import Links
from bot.mapping import Mapping
from bot.store import Store
from bot.templates import TemplateBook


def event(i, type_, **payload):
    return {"id": i, "type": type_, "at": "2026-12-09T19:20:00-06:00", "payload": payload}


def write_events(directory, events, name="events-1.jsonl"):
    with open(Path(directory) / name, "a", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")


def make(tmp):
    cfg = c.make_config(events_dir=str(tmp))
    store = Store(Path(tmp) / "state" / "s.json")
    mapping = Mapping()
    mapping.by_discord = {555: "p_aaaa1111"}
    mapping.by_player = {"p_aaaa1111": 555}
    mapping.loaded_at = 1e12
    queue = DraftQueue(store, 20)
    ann = Announcer(cfg, TemplateBook(cfg.templates_dir, store), mapping, Links(c.SITE), queue)
    return cfg, store, EventFeed(tmp, store), ann, queue


def test_dedupe_and_restart():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    write_events(tmp, [event("1", "sim_started", sim_id="s1"), event("2", "recap", day=3, headline="Busy night")])
    first = feed.new_events()
    assert [e["id"] for e in first] == ["1", "2"]
    for e in first:
        feed.mark(e)
    store.save()
    assert feed.new_events() == []
    write_events(tmp, [event("2", "recap"), event("3", "sim_finished", sim_id="s1", duration_s=125)])
    store2 = Store(Path(tmp) / "state" / "s.json")
    feed2 = EventFeed(tmp, store2)
    assert [e["id"] for e in feed2.new_events()] == ["3"]
    assert store2.get("last_event_id") == "2"


def test_bad_lines_ignored():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    (Path(tmp) / "events-1.jsonl").write_text('not json\n{"id": 5}\n' + json.dumps(event("6", "recap")) + "\n")
    assert [e["id"] for e in feed.new_events()] == ["6"]


def test_routing_and_pings():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    posts = ann.handle(event("1", "sim_failed", sim_id="s1", error="boom", step="export"))
    assert posts[0].channel == "ops" and "<@99>" in posts[0].content and posts[0].mention_ids == [99]

    posts = ann.handle(event("2", "milestone", kind="career_high", player_id="p_aaaa1111", name="Cheddar Jones",
                             stat="pts", value=40, team={"name": "Wheel City", "color": "#2255cc"}))
    assert posts[0].channel == "milestones" and "<@555>" in posts[0].content
    assert posts[0].embed["color"] == 0x2255CC
    assert posts[0].embed["url"].endswith("player.html?id=p_aaaa1111")

    posts = ann.handle(event("3", "milestone", kind="record", player_id="p_zzzz", name="Stranger", stat="pts", value=60))
    assert posts[0].content == "" and posts[0].mention_ids == []

    posts = ann.handle(event("4", "recap", day=3, headline="Quiet", friends=[
        {"player_id": "p_aaaa1111", "name": "Cheddar Jones", "team": "Wheel City", "line": "30 pts"}]))
    assert posts[0].channel == "daily" and posts[0].mention_ids == [555]

    posts = ann.handle(event("6", "highlight", kind="clutch", player_id="p_aaaa1111", name="Cheddar Jones",
                             play="a game-winning three pointer at the buzzer", score="88-86", team="Wheel City",
                             opp={"name": "Mold Town"}, title="Game winner"))
    assert posts[0].channel == "milestones" and posts[0].mention_ids == [555] and "{" not in posts[0].embed["description"]
    posts = ann.handle(event("7", "highlight", kind="marathon", team="Wheel City", opp="Mold Town", score="120-118",
                             overtimes=3))
    assert posts[0].mention_ids == [] and "Wheel City" in posts[0].embed["description"]

    posts = ann.handle(event("8", "audit", sim_id="s9", problems=["pro teams average 70.0 points"]))
    assert posts[0].channel == "ops" and "70.0" in posts[0].embed["description"]

    assert ann.handle(event("5", "challenge_result", player_id="p_aaaa1111", name="Cheddar Jones", passed=False)) == []
    done = ann.handle(event("6", "challenge_result", player_id="p_aaaa1111", name="Cheddar Jones", passed=True,
                            challenge="Hit 3 threes", tier="easy", points=3))
    assert "<@555>" in done[0].content
    assert ann.handle(event("7", "unknown_type")) == []
    got = ann.handle(event("9", "trait_earned", player_id="p_aaaa1111", name="Cheddar Jones", trait="Sniper", tier="Bronze",
                           count=20, what="threes made"))
    assert "<@555>" in got[0].content and got[0].embed["title"] == "Bronze Sniper"
    assert got[0].embed["description"] == "Earned with 20 threes made."


def test_signing_can_name_the_prep_team():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    templates = Path(tmp) / "tpl"
    templates.mkdir()
    (templates / "signing.json").write_text(json.dumps({"placeholders": ["name", "school", "from_team"], "situations": {
        "default": ["{name} goes from {from_team} to {school}."]}}))
    ann.book = TemplateBook(templates, store)
    college = {"name": "Brie University", "color": "#2255cc"}
    posts = ann.handle(event("1", "signing", player_id="p_zzzz", name="Gouda Smith", school="Brie University",
                             team=college, from_team="Wheel City Prep", rank=9))
    assert posts[0].embed["description"] == "Gouda Smith goes from Wheel City Prep to Brie University."
    posts = ann.handle(event("3", "signing", player_id="p_zzzz", name="Gouda Smith", school="Brie University",
                             team=college, from_team={"name": "Wheel City Prep"}, rank=9))
    assert posts[0].embed["description"] == "Gouda Smith goes from Wheel City Prep to Brie University."
    posts = ann.handle(event("2", "signing", player_id="p_zzzz", name="Gouda Smith", school="Brie University",
                             team=college, rank=9))
    assert "{" not in posts[0].embed["description"] and "Brie University" in posts[0].embed["description"]


def test_draft_events_are_queued_not_posted():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    assert ann.handle(event("1", "draft_start", league="Pro", picks_total=2)) == []
    ann.handle(event("2", "draft_pick", pick=1, round=1, team={"name": "Wheel City"}, player_id="p_zzzz", name="Gouda Smith", pos="PG"))
    ann.handle(event("3", "draft_pick", pick=2, round=1, team="Brie Town", player_id="p_aaaa1111", name="Cheddar Jones", pos="SG"))
    ann.handle(event("4", "draft_end"))
    assert len(queue) == 4
    items = store.get("draft_queue")
    friend = items[2]
    assert "<@555>" in friend["content"] and friend["embed"]["title"].startswith("PICK #2")
    assert "title" not in items[1]["embed"]


def test_move_events_post_and_ping_the_owner():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    team = {"name": "Wheel City", "abbr": "WHL", "color": "#2255cc"}
    old = {"name": "Brie Town", "abbr": "BRT", "color": "#aa3300"}
    base = {"player_id": "p_aaaa1111", "name": "Cheddar Jones", "season": 1}
    posts = {
        "move_request": ann.handle(event("m1", "move_request", kind="portal", level="college", team=old, **base)),
        "transfer_offers": ann.handle(event("m2", "transfer_offers", kind="portal", count=2, teams=["Wheel City", "X"], **base)),
        "transfer": ann.handle(event("m3", "transfer", team=team, from_team=old, would_be=4, level="college", **base)),
        "trade": ann.handle(event("m4", "trade", team=team, from_team=old, partner="Gouda Smith", **base)),
        "move_denied": ann.handle(event("m5", "move_denied", kind="trade", reason="no_deal", **base)),
    }
    for kind, out in posts.items():
        assert len(out) == 1 and out[0].mention_ids == [555], kind
    assert posts["transfer"][0].channel == "milestones" and "No. 4" in posts["transfer"][0].embed["description"]
    assert "Gouda Smith" in posts["trade"][0].embed["description"]
    assert posts["move_denied"][0].channel == "daily"
    stranger = dict(base, player_id="p_zzzz9999")
    assert ann.handle(event("m6", "move_denied", reason="no_deal", **stranger)) == []
    assert ann.handle(event("m7", "trade", team=team, from_team=old, **stranger))[0].mention_ids == []
    write_events(tmp, [event("m8", "transfer", **base)])
    assert [e["type"] for e in feed.new_events()] == ["transfer"]


def test_web_data_env_matches_the_engine():
    from bot.config import Config
    assert Config.from_env({"CV_WEB_DATA_DIR": "/srv/data"}).web_data == "/srv/data"
    assert Config.from_env({"CV_WEB_DATA": "/old"}).web_data == "/old", "the old name still works"
    assert Config.from_env({"CV_WEB_DATA_DIR": "/new", "CV_WEB_DATA": "/old"}).web_data == "/new"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
