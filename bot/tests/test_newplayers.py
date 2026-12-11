import tempfile
from pathlib import Path

import _common as c
from bot.app import Runtime
from bot.config import Config
from bot.mapping import discord_id as discord_id_of
from bot.newplayers import NewPlayerWatch, comp_for, height
from bot.store import Store
from bot.templates import TemplateBook

ROOT = Path(__file__).resolve().parents[2]
SHAPE = ["InsideScoring", "JumpShot", "FtShot", "3pShot", "3pUsage", "Handling", "Passing",
         "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb",
         "Strength", "Quickness", "Jumping"]


def ratings(**high):
    return {k: high.get(k, 30) for k in SHAPE}


def shape(r):
    from commissioner.archetypes import shape_of
    return shape_of(r, SHAPE)


SHOOTER = ratings(JumpShot=80, **{"3pShot": 80, "3pUsage": 80}, FtShot=75)
BIG = ratings(InsideScoring=80, Blocking=80, OReb=80, DReb=80, Strength=75)
POOL = [
    {"name": "Splash Guard", "pos": "PG", "shape": shape(SHOOTER)},
    {"name": "Paint Guard", "pos": "PG", "shape": shape(BIG)},
    {"name": "Rim Centre", "pos": "C", "shape": shape(BIG)},
    {"name": "Stretch Centre", "pos": "C", "shape": shape(SHOOTER)},
]


class FakeSupabase:
    def __init__(self, rows, users=None):
        self.rows = rows
        self.users = users or {}
        self.calls = []

    def __call__(self, path):
        self.calls.append(path)
        if path.startswith("/auth/v1/admin/users/"):
            uid = path.rsplit("/", 1)[1]
            if uid not in self.users:
                raise OSError("404")
            return self.users[uid]
        return list(self.rows)


def row(i, first="Cheddar", pos="PG", r=SHOOTER, profile="u1", at="2026-12-10T22:00:00+00:00"):
    return {"id": f"id{i}", "profile_id": profile, "first_name": first, "last_name": "Jones", "jersey": 3,
            "position": pos, "height_in": 76, "ratings": r, "created_at": at}


def make(rows, users=None, templates=None):
    store = Store(Path(tempfile.mkdtemp()) / "s.json")
    book = TemplateBook(templates or tempfile.mkdtemp(), store)
    fake = FakeSupabase(rows, users)
    clock = [0.0]
    watch = NewPlayerWatch("https://sb.example", "key", store, book, every=30, clock=lambda: clock[0],
                           fetch=fake, pool=POOL)
    return watch, fake, store, clock


def test_height_and_comp_by_position():
    assert height(76) == "6'4\"" and height(None) == "" and height(0) == ""
    assert comp_for(SHOOTER, "PG", POOL) == "Splash Guard"
    assert comp_for(BIG, "C", POOL) == "Rim Centre"
    assert comp_for(SHOOTER, "C", POOL) == "Stretch Centre", "position first, then style"
    assert comp_for(BIG, "SF", POOL) in ("Paint Guard", "Rim Centre"), "no one at his position: use everyone"
    assert comp_for({}, "PG", POOL) == "", "no ratings, no guess"


def test_real_pool_gives_a_real_name():
    if not (ROOT / "site" / "data" / "nba-archetypes.json").is_file():
        return
    name = comp_for(SHOOTER, "SG")
    assert name and " " in name, name


def test_first_poll_seeds_without_posting():
    watch, fake, store, clock = make([row(1), row(2)])
    assert watch.poll() == []
    assert store.get("new_players")["announced"] == ["id1", "id2"]
    assert "limit=1000" in fake.calls[0] and "created_at=gt" not in fake.calls[0]


def test_new_player_is_announced_once_with_ping():
    users = {"u1": {"identities": [{"provider": "discord", "identity_data": {"provider_id": "123456789012345678"}}]}}
    watch, fake, store, clock = make([row(1)], users)
    watch.poll()
    fake.rows = [row(1), row(2, first="Gouda", at="2026-12-10T23:00:00+00:00")]
    assert watch.poll() == [], "throttled until `every` seconds pass"
    clock[0] = 31
    posts = watch.poll()
    assert len(posts) == 1
    post = posts[0]
    assert post.channel == "players" and post.mention_ids == [123456789012345678]
    assert "<@123456789012345678>" in post.content and "Gouda Jones" in post.content
    assert "Shades of Splash Guard" in post.content
    assert post.embed and post.embed["title"] == "Gouda Jones  #3" and any(f["value"].startswith("6'4\"") for f in post.embed["fields"])
    assert post.file == "" and "image" not in post.embed, "no portrait folder: no picture"
    assert "created_at=gt.2026-12-10T21%3A50%3A00%2B00%3A00" in fake.calls[-2], fake.calls
    clock[0] = 62
    assert watch.poll() == [], "never twice"
    assert store.get("new_players")["since"].startswith("2026-12-10T23:00:00")


def test_unlinked_creator_and_missing_comp():
    watch, fake, store, clock = make([])
    watch.poll()
    fake.rows = [row(5, profile="nobody"), row(6, first="Flat", r={k: 50 for k in SHAPE})]
    posts = watch.poll(force=True)
    assert [p.mention_ids for p in posts] == [[], []]
    assert "<@" not in posts[0].content and "Shades of Splash Guard" in posts[0].content
    assert "Flat Jones" in posts[1].content and "Shades" not in posts[1].content


def test_shipped_templates_fill_every_slot():
    watch, fake, store, clock = make([], {"u1": {"user_metadata": {"provider_id": "123456789012345678"}}},
                                     templates=str(ROOT / "content" / "templates"))
    watch.poll()
    fake.rows = [row(i, first=f"P{i}", at=f"2026-12-10T22:{i:02d}:00+00:00") for i in range(1, 9)]
    for post in watch.poll(force=True):
        assert "{" not in post.content and "shades of splash guard" in post.content.lower(), post.content
        assert "<@123456789012345678>" in post.content


def test_discord_id_sources():
    assert discord_id_of({"user_metadata": {"sub": "123456789012345678"}}) == 123456789012345678
    assert discord_id_of({"identities": [{"provider": "email", "id": "123456789012345678"}]}) is None
    assert discord_id_of({"user_metadata": {"provider_id": "not-a-number"}}) is None


def test_errors_and_no_supabase_are_quiet():
    watch, fake, store, clock = make([])

    def boom(path):
        raise OSError("down")
    watch.fetch = boom
    assert watch.poll() == []
    assert not store.get("new_players", {}).get("since"), "a failed poll does not move the watermark"
    store2 = Store(Path(tempfile.mkdtemp()) / "s.json")
    assert NewPlayerWatch("", "", store2, TemplateBook(tempfile.mkdtemp(), store2)).poll() == []


def test_channel_falls_back_to_draft_and_env():
    assert c.make_config().channel("players") == 11
    assert c.make_config(channel_players=77).channel("players") == 77
    cfg = Config.from_env({"CV_CHANNEL_PLAYERS": "5", "CV_NEW_PLAYER_SECONDS": "45"})
    assert cfg.channel_players == 5 and cfg.new_player_seconds == 45


def test_runtime_wires_the_watch():
    tmp = tempfile.mkdtemp()
    rt = Runtime(c.make_config(events_dir=tmp, state_file=str(Path(tmp) / "s.json")))
    assert rt.process_new_events() == [], "no Supabase configured: nothing, no crash"
    assert rt.newplayers.store is rt.store


def card_row(**extra):
    base = row(9, first="Tom", pos="SG", r=SHOOTER)
    base.update(height_in=79, height_target=86, growth="giants", weight=193, build="lean", nationality="CA",
                archetype="microwave", archetype2=None, jersey=34,
                sliders={"threes": 1, "post_up": 0, "attack_rim": -1}, avatar={"skin": "s9", "number": 34})
    base.update(extra)
    return base


SG_POOL = [{"name": n, "pos": "SG", "shape": shape(ratings(JumpShot=80 - i, **{"3pShot": 78 + i}))}
           for i, n in enumerate(["One Guard", "Two Guard", "Three Guard", "Four Guard"])]


def test_card_has_three_comps_and_the_creators_choices():
    from bot.playercard import build_card, comps
    matches = comps(SHOOTER, "SG", 3, SG_POOL)
    assert len(matches) == 3
    card = build_card(card_row(), matches, "<@123456789012345678>", portrait=True)
    fields = {f["name"]: f["value"] for f in card["fields"]}
    assert card["title"] == "Tom Jones  #34" and card["image"] == {"url": "attachment://portrait.png"}
    assert fields["Position"] == "Shooting Guard (SG)"
    assert fields["Height"] == "6'7\"\nDreams of 7'2\" (giant genes)"
    assert fields["Body"] == "193 lb · Lean" and fields["Jersey"] == "#34"
    assert fields["From"].endswith("Canada") and fields["Made by"] == "<@123456789012345678>"
    assert fields["Plays like"].count("% match") == 3 and "One Guard" in fields["Plays like"]
    assert fields["Game"] == "Threes: Lets it fly\nAttack the rim: Stays outside", "zero sliders are left out"
    assert fields["Best tools"].startswith("Jumper **80**")
    assert card["description"].startswith("**") and "Canada" not in card["description"].split("\n")[0]
    assert "🇨🇦 *" in card["description"], "a Canadian line under the archetype"
    assert card["timestamp"] == "2026-12-10T22:00:00+00:00"


def test_card_without_extras_stays_valid():
    from bot.playercard import archetype_title, build_card, saying
    card = build_card(card_row(nationality=None, archetype="glass_cleaner", archetype2="sniper",
                               height_target=79, sliders={}), [], "")
    fields = {f["name"]: f["value"] for f in card["fields"]}
    assert "From" not in fields and "Plays like" not in fields and "Made by" not in fields and "Game" not in fields
    assert fields["Height"] == "6'7\"", "no dream line when the dream is today's height"
    assert "image" not in card
    assert archetype_title("glass_cleaner", "sniper")[0].endswith("with a side of Splash Merchant")
    assert saying("ZZ") == "" and saying(None) == ""
    assert "Fiji" in saying("FJ"), "unlisted countries use the default lines"
    for f in card["fields"]:
        assert f["value"], f


def test_portrait_is_attached_when_it_renders():
    calls = []

    def fake_render(avatar, out, node):
        calls.append((avatar, out.name, node))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"png")
        return True
    watch, fake, store, clock = make([])
    watch.portraits, watch.render, watch.node = Path(tempfile.mkdtemp()) / "portraits", fake_render, "nodeX"
    post = watch.announce(card_row())
    assert calls == [({"skin": "s9", "number": 34}, "id9.png", "nodeX")]
    assert post.file.endswith("id9.png") and post.embed["image"]["url"] == "attachment://portrait.png"
    watch.render = lambda *a: False
    post = watch.announce(card_row())
    assert post.file == "" and "image" not in post.embed


def test_real_portrait_render():
    import shutil
    from bot.playercard import render_portrait
    if not shutil.which("node"):
        return
    out = Path(tempfile.mkdtemp()) / "p.png"
    assert render_portrait({"skin": "s9", "number": 34, "hair": "receding"}, out)
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert not render_portrait({}, Path(tempfile.mkdtemp()) / "none.png"), "no avatar, no file"


def test_old_queued_posts_still_load():
    from bot.draftq import Post
    assert Post.from_dict({"channel": "draft", "content": "x", "embed": None, "mention_ids": []}).file == ""


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
