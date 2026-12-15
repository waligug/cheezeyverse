import subprocess

import _common as c
from bot.engine_cli import run_engine
from bot.handlers import Handlers
from bot.links import Links
from bot.mapping import Mapping
from bot.sitedata import SiteData


def make(**cfg_overrides):
    web = c.make_web_data()
    cfg = c.make_config(web_data=str(web), **cfg_overrides)
    mapping = Mapping()
    mapping.by_discord = {555: "p_aaaa1111"}
    mapping.by_player = {"p_aaaa1111": 555}
    mapping.loaded_at = 1e12
    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="paused", stderr="")

    return Handlers(cfg, SiteData(str(web)), mapping, Links(c.SITE), runner), calls, cfg


def test_me_and_player():
    h, _, _ = make()
    e = h.me(555)
    assert e["title"] == "Cheddar Jones" and e["color"] == 0x2255CC
    assert e["url"] == f"{c.SITE}/player.html?id=p_aaaa1111"
    assert e["thumbnail"]["url"] == f"{c.SITE}/img/avatars/p_aaaa1111.png"
    assert any(f["name"] == "Next sim" for f in e["fields"])
    assert "unknown" not in h.player("cheddar")["title"].lower()
    assert "I can not find" in h.me(777)["description"]
    assert "No player" in h.player("nobody")["description"]


def test_league_views():
    h, _, _ = make()
    s = h.standings()
    assert s["title"] == "Pro standings" and s["description"].splitlines()[0].count("Brie Town") == 1
    assert "Cheddar Jones" in h.leaders("pro")["fields"][0]["value"]
    sched = h.schedule("Pro", "wheel")
    assert "Final: Brie Town 99 - Wheel City 101" in sched["description"] and "Next:" in sched["description"]
    assert "do not know" in h.standings("nope")["description"]
    assert "No standings" in h.standings("college")["description"]
    assert "Gouda Smith" in h.draftboard()["description"]
    assert "shooter" in h.tree(555)["description"]


def test_sim_admin_only():
    h, calls, cfg = make()
    assert h.sim("pause", 2)["description"] == "Admins only."
    assert calls == []


def test_sim_runs_engine_cli():
    import tempfile
    from pathlib import Path
    engine = Path(tempfile.mkdtemp())
    (engine / "run.py").write_text("")
    h, calls, cfg = make(engine_dir=str(engine))
    out = h.sim("pause", 1)
    assert calls and calls[0][-1] == "pause" and "paused" in out["description"] and out["color"] == 0x57F287
    h.sim("log", 1)
    assert calls[-1][-1] == "status"


def test_engine_timeout_and_missing():
    import tempfile
    from pathlib import Path
    ok, msg = run_engine(c.make_config(engine_dir="/nonexistent"), "pause")
    assert not ok and "not found" in msg
    engine = Path(tempfile.mkdtemp())
    (engine / "run.py").write_text("")

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 1)

    ok, msg = run_engine(c.make_config(engine_dir=str(engine)), "now", runner=slow)
    assert not ok and "timed out" in msg


def test_mapping_from_supabase_and_fallback():
    import json
    import tempfile
    from pathlib import Path

    def users():
        return [{"id": "u1", "identities": [{"provider": "discord", "identity_data": {"provider_id": "555"}}]},
                {"id": "u2", "user_metadata": {"provider_id": "777"}}, {"id": "u3", "identities": []}]

    def fetch(table, query):
        assert table == "cv2_players" and "status=in." in query
        return [{"id": "uuid-1", "public_id": "p_aaaa1111", "profile_id": "u1"},
                {"id": "uuid-2", "public_id": None, "profile_id": "u2"}, {"id": "uuid-3", "profile_id": "u3"},
                {"id": "uuid-4", "public_id": "p_bbbb2222", "profile_id": "u1"}]

    m = Mapping("http://x", "k", fetch=fetch, fetch_users=users)
    assert m.refresh() and m.player_for(555) == "p_aaaa1111" and m.mention("p_aaaa1111") == "<@555>"
    assert m.mention("uuid-1") == "<@555>" and m.player_for(777) == "uuid-2" and m.discord_for("uuid-3") is None
    assert m.players_for(555) == ["p_aaaa1111", "uuid-1", "p_bbbb2222", "uuid-4"] and m.mention("p_bbbb2222") == "<@555>"

    f = Path(tempfile.mkdtemp()) / "m.json"
    f.write_text(json.dumps([{"discord_id": "9", "player_id": "p_9"}]))

    def boom(table, query):
        raise OSError("down")

    m2 = Mapping("http://x", "k", str(f), fetch=boom)
    assert m2.refresh() and m2.discord_for("p_9") == 9


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
