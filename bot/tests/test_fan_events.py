import tempfile

import _common as c  # noqa: F401
from test_events import event, make


def test_fan_milestone_posts_and_pings_the_owner():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    posts = ann.handle(event("f1", "fan_milestone", player_id="p_aaaa1111", name="Cheddar Jones", fans=10000, total=10240,
                             level="college", text="Cheddar Jones passes 10,000 fans. Strangers know his name now."))
    assert len(posts) == 1 and posts[0].channel == "milestones" and posts[0].mention_ids == [555]
    assert posts[0].embed["title"] == "10,000 fans" and posts[0].embed["url"].endswith("fans.html?player=p_aaaa1111")
    stranger = ann.handle(event("f2", "fan_milestone", player_id="p_zzzz9999", name="Gouda Smith", fans=1000))
    assert stranger[0].mention_ids == [] and "1,000" in stranger[0].embed["description"]


def test_brand_deal_signed_posts():
    tmp = tempfile.mkdtemp()
    cfg, store, feed, ann, queue = make(tmp)
    posts = ann.handle(event("b1", "brand_deal_signed", player_id="p_aaaa1111", name="Cheddar Jones",
                             brand="Gooch's Pizza Barn", pay=1, sims=6, level="prep"))
    assert posts[0].mention_ids == [555] and "Gooch's Pizza Barn" in posts[0].embed["title"]
    assert any(f["value"] == "6 sims" for f in posts[0].embed.get("fields", [])), posts[0].embed


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
