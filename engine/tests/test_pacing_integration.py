"""Step 0 & integration tests: frozen baselines, settings reader, claim snapshot routing, and off-mode identity."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "engine"))
sys.path.insert(0, str(HERE))

from cv.adapters import exporter, outbound, season_begin  # noqa: E402
from cv.season import pacing, postsim, progress_view, training, traits, trust  # noqa: E402
from cv.store import gateway, rows  # noqa: E402
from cv.zengm import extras, mapping  # noqa: E402

FROZEN_TREE_SHA256 = "c5bd27a349717a36fe42d4f0b18f29c5fe06407f472f664b4e072c3008710a6e"
FROZEN_TREE_NODE_COUNT = 244


def _load_content():
    raw_train = json.loads((REPO / "game" / "training.json").read_text(encoding="utf-8"))
    raw_sliders = json.loads((REPO / "game" / "sliders.json").read_text(encoding="utf-8"))
    raw_tree = json.loads((REPO / "game" / "tree.json").read_text(encoding="utf-8"))
    raw_cards = json.loads((REPO / "content" / "choice_cards.json").read_text(encoding="utf-8"))
    raw_ch = json.loads((REPO / "content" / "challenges.json").read_text(encoding="utf-8"))
    ch_list = raw_ch["challenges"] if isinstance(raw_ch, dict) and "challenges" in raw_ch else raw_ch
    cards_list = raw_cards["cards"] if isinstance(raw_cards, dict) and "cards" in raw_cards else raw_cards
    return {
        "training": training.load_training(raw_train),
        "sliders": training.load_sliders(raw_sliders),
        "tree": {"nodes": {n["id"]: n for n in raw_tree["nodes"]}},
        "cards": {c["id"]: c for c in cards_list},
        "challenges": {c["id"]: c for c in ch_list},
    }


def test_frozen_catalog_bundle_and_policy_grants():
    tree_bytes = (REPO / "game" / "tree.json").read_bytes()
    assert hashlib.sha256(tree_bytes).hexdigest() == FROZEN_TREE_SHA256, "tree.json hash changed unexpectedly"
    tree = json.loads(tree_bytes.decode("utf-8"))
    assert len(tree["nodes"]) == FROZEN_TREE_NODE_COUNT
    policies = (REPO / "db" / "policies.sql").read_text(encoding="utf-8")
    m = re.search(r"grant select \(([^)]+)\)\s+on public\.cv2_players to anon, authenticated;", policies, re.S)
    assert m, "public cv2_players column grant list missing from policies.sql"
    cols = {c.strip() for c in m.group(1).split(",")}
    assert "pinned_trait" not in cols and "owner_progress" not in cols
    assert "cv2_pin_trait" in policies
    # Verify cv2_pin_trait fixed trait ID list matches traits.CATALOG exactly
    mig = (REPO / "db" / "migrations" / "2026-12-19-progress.sql").read_text(encoding="utf-8")
    m_ids = re.search(r"trait_id in \(([^)]+)\)", mig, re.S)
    assert m_ids, "trait_id allowlist missing from migration"
    sql_ids = re.findall(r"'([^']+)'", m_ids.group(1))
    assert sql_ids == list(traits.CATALOG.keys()), f"SQL IDs {sql_ids} != CATALOG {list(traits.CATALOG)}"


def test_flag_parsing_rules():
    assert pacing.is_enabled(True) is True
    for bad in (False, None, "true", "True", "1", 1, 0, [], {}, {"v": True}):
        assert pacing.is_enabled(bad) is False, f"expected False for {bad!r}"
    gw = gateway.MemoryGateway()
    gw.set_setting("progress_view_v1", True)
    gw.set_setting("trait_loadout_v1", "true")
    gw.set_setting("playbook_v1", 1)
    gw.set_setting("fork_v1", None)
    flags = pacing.read_flags(gw)
    assert flags == {
        "progress_view_v1": True,
        "trait_loadout_v1": False,
        "playbook_v1": False,
        "fork_v1": False,
        "three_cap_v1": False,
        "pro_audition_v1": False,
    }


def _make_hub(gw):
    class _Cfg:
        engine = "fake"

    class _Hub:
        def __init__(self, g):
            self.gateway = g
            self.config = _Cfg()
            self.seed = "cv"
            self.pulled = False
            self.saves = 0
            self.content = _load_content()
            self.uni = {
                "calendar": {"season": 2030, "phase": "regular", "sims_in_phase": 0},
                "planned": {"key": "2030-reg-1", "kind": "regular", "number": 1, "season": 2030},
                "db": {"sims": {}, "current": None},
                "players": {},
                "deals": {},
                "offers": {},
                "teams": {"ALB": {"id": "ALB", "league": "prep", "name": "Albs"}},
                "slots": {"prep": {"ALB": [{"fid": "1", "claimed_by": None, "team": "ALB"}]}},
                "ledger": {},
                "news": [],
                "events": [],
                "recorded": {},
            }

        def save(self):
            self.saves += 1

    return _Hub(gw)


def test_failed_settings_read_aborts_claim_and_retries():
    pid = "11111111-1111-1111-1111-111111111111"
    gw = gateway.MemoryGateway([{
        "id": pid, "first_name": "Test", "last_name": "Guy", "jersey": 5, "position": "SG",
        "height_in": 76, "weight": 190, "status": "active", "level": "prep", "team": "ALB",
        "ratings": {"3pShot": 55, "JumpShot": 52, "InsideScoring": 48, "FtShot": 60, "Handling": 50,
                    "Passing": 50, "PerimeterDefense": 50, "PostDefense": 45, "Stealing": 48,
                    "Blocking": 40, "OReb": 42, "DReb": 46, "Quickness": 52, "Jumping": 50,
                    "Strength": 48, "Stamina": 55, "3pUsage": 45, "Fouling": 35},
        "sliders": {"threes": 1}, "slider_ranges": {"threes": {"lo": -1, "hi": 1}},
        "path": "shooter", "specialty": "sniper", "pinned_trait": "sniper",
    }])
    gw.set_setting("progress_view_v1", True)
    hub = _make_hub(gw)
    real_settings = gw.settings
    gw.settings = lambda: (_ for _ in ()).throw(RuntimeError("network timeout"))
    try:
        season_begin.claim_and_pull(hub)
        assert False, "expected RuntimeError on failed settings read"
    except RuntimeError as exc:
        assert "network timeout" in str(exc)
    assert hub.uni["db"]["current"] is None, "current must not be saved when settings read fails"
    assert hub.saves == 0

    # Retry succeeds and reuses the running sim, snapshotting flags once
    gw.settings = real_settings
    season_begin.claim_and_pull(hub)
    assert hub.uni["db"]["current"]["key"] == "2030-reg-1"
    assert hub.uni["db"]["pacing_flags"]["key"] == "2030-reg-1"
    assert hub.uni["db"]["pacing_flags"]["flags"]["progress_view_v1"] is True
    fid = rows.friend_id(pid)
    p = hub.uni["players"][fid]
    assert p["specialty"] == "sniper"
    assert p["pinned_trait"] == "sniper"
    assert p["pacing"]["key"] == "2030-reg-1"
    assert p["pacing"]["flags"]["progress_view_v1"] is True
    assert p["pacing"]["flags"]["trait_loadout_v1"] is False

    # Mutating settings mid-claim does not change snapshot on retry before pulled_for
    gw.set_setting("progress_view_v1", False)
    gw.set_setting("trait_loadout_v1", True)
    hub.uni["pulled_for"] = None
    season_begin.claim_and_pull(hub)
    assert p["pacing"]["flags"]["progress_view_v1"] is True
    assert p["pacing"]["flags"]["trait_loadout_v1"] is False

    # Explicit null specialty & pinned_trait propagate in sync_from_row
    gw.players[pid]["specialty"] = None
    gw.players[pid]["pinned_trait"] = None
    rows.sync_from_row(p, gw.live_players()[0], None)
    assert p["specialty"] is None
    assert p["pinned_trait"] is None


def test_old_inflight_claim_without_snapshot_uses_legacy():
    uni = {"db": {"current": {"key": "2030-reg-9", "id": 9}}}
    flags = pacing.snapshot_flags(uni, "2030-reg-9")
    assert flags == pacing.legacy_flags()
    assert not any(flags.values())


def test_off_mode_identity_and_no_public_leak():
    content = _load_content()
    base_player = {
        "id": "p_11111111", "db_id": "11111111-1111-1111-1111-111111111111",
        "name": "Off Mode", "first": "Off", "last": "Mode", "friend": True,
        "status": "active", "level": "prep", "team": "ALB", "age": 16, "class_year": 2,
        "pos": "SG", "height": 76, "weight": 190, "jersey": 5,
        "ratings": {"3pShot": 58, "JumpShot": 54, "InsideScoring": 48, "FtShot": 60, "Handling": 50,
                    "Passing": 50, "PerimeterDefense": 50, "PostDefense": 45, "Stealing": 48,
                    "Blocking": 40, "OReb": 42, "DReb": 46, "Quickness": 52, "Jumping": 50,
                    "Strength": 48, "Stamina": 55},
        "potentials": {"3pShotPot": 75, "JumpShotPot": 72},
        "tendencies": {"3pUsage": 45, "Fouling": 35},
        "base_tendencies": {"3pUsage": 45, "Fouling": 35},
        "sliders": {"threes": 1, "attack_rim": -1},
        "slider_ranges": {"threes": {"lo": -1, "hi": 1}, "attack_rim": {"lo": -1, "hi": 1}},
        "week": {"focus": "shooting", "challenge_pick": None},
        "last_focus": "shooting", "morale": 56, "trust": 60, "trust_team": "ALB",
        "nodes": [], "points": 20, "fans": 50, "accum": {"3pShot": 0.94},
        "pinned_trait": "sniper",
    }
    p_off = copy.deepcopy(base_player)
    p_off["pacing"] = {"key": "2030-reg-1", "flags": pacing.legacy_flags()}
    p_leg = copy.deepcopy(base_player)

    # 1. Training bit-for-bit identity
    col = training.TrainingCollector(p_off, "2030-reg-1")
    r_off = training.apply_sim_training(p_off, content["training"], content["sliders"], collector=col)
    r_leg = training.apply_sim_training(p_leg, content["training"], content["sliders"])
    assert r_off == r_leg
    assert p_off["ratings"] == p_leg["ratings"]
    assert p_off["accum"] == p_leg["accum"]
    assert p_off["morale"] == p_leg["morale"]
    assert p_off["tendencies"] == p_leg["tendencies"]
    p_off["training_last"] = col.snapshot(p_off)

    # 2. Traits & game inputs bit-for-bit identity
    line = {"day": 1, "min": 28, "pts": 18, "fgm": 7, "fga": 12, "tpm": 4, "tpa": 8, "ftm": 0, "fta": 0,
            "oreb": 1, "reb": 4, "ast": 3, "stl": 1, "blk": 0, "tov": 1, "pf": 2, "played": True}
    assert traits.settle(p_off, [line], "2030-reg-1", seq=1) == traits.settle(p_leg, [line], "2030-reg-1", seq=1)
    traits.settle_trial(p_off, "2030-reg-1")
    assert "trait_trial" not in p_off
    sp_off = traits.apply(extras.apply_nodes(mapping.sim_player(p_off, 1), p_off["nodes"]), p_off)
    sp_leg = traits.apply(extras.apply_nodes(mapping.sim_player(p_leg, 1), p_leg["nodes"]), p_leg)
    assert sp_off == sp_leg
    assert traits.injury_scale(p_off) == traits.injury_scale(p_leg)
    assert traits.public(p_off) == traits.public(p_leg)

    # 3. Trust & private snapshot
    trust.settle_sim(p_off, [line], None, p_off["week"], "2030-reg-1")
    trust.settle_sim(p_leg, [line], None, p_leg["week"], "2030-reg-1")
    assert trust.public(p_off) == trust.public(p_leg)

    p_off["owner_progress"] = progress_view.build_snapshot(p_off, "2030-reg-1")
    upd = rows.player_update(p_off)
    assert "owner_progress" in upd and "pinned_trait" not in upd
    assert upd["owner_progress"]["v"] == 1
    assert upd["owner_progress"]["key"] == "2030-reg-1"

    # 4. Exporter public JSON never leaks private fields
    class _FakeHub:
        seed = "cv"

    exp = exporter.SiteExporter.__new__(exporter.SiteExporter)
    exp.hub = _FakeHub()
    pub_page = {"ratings_kind": "numbers"}
    exp._settled(pub_page, p_off)
    for secret in ("owner_progress", "pinned_trait", "pacing", "training_last", "trait_trial"):
        assert secret not in pub_page, f"private field {secret} leaked to public export"


def test_progress_sql_and_pin_rpc_pglite():
    from cv.runner import migrate
    if not migrate.PGLITE_DEFAULT.is_file():
        return
    db = REPO / "db"
    client = migrate.LocalPGliteClient(migrate.PGLITE_DEFAULT)
    try:
        client.execute((db / "tests" / "auth_stub.sql").read_text(encoding="utf-8"))
        for fname in ("schema.sql", "functions.sql", "functions_windows.sql", "functions_pacing.sql", "policies.sql", "engine.sql"):
            sql = (db / fname).read_text(encoding="utf-8").replace("create extension if not exists pgcrypto;", "")
            client.execute(sql)
        mig = (db / "migrations" / "2026-12-19-progress.sql").read_text(encoding="utf-8")
        client.run_in_tx(mig, "select 1;")
        client.run_in_tx(mig, "select 1;")  # safe twice
        client.execute((db / "tests" / "progress.sql").read_text(encoding="utf-8"))

        a = "00000000-0000-0000-0000-00000000000a"
        b = "00000000-0000-0000-0000-00000000000b"
        client.execute(f"insert into auth.users(id,email) values ('{a}','a@x.com'),('{b}','b@x.com')")
        prog_a = json.dumps({"traits": {"earned": ["sniper", "general"], "preview": "bucket"}})
        prog_b = json.dumps({"traits": {"earned": ["sniper"]}})
        pa = client.query(
            f"insert into public.cv2_players(profile_id,first_name,last_name,jersey,position,height_in,weight,status,level,team,points,owner_progress) "
            f"values ('{a}','Al','One',1,'PG',75,185,'active','prep','ALB',50,'{prog_a}'::jsonb) returning id"
        )[0]["id"]
        pb = client.query(
            f"insert into public.cv2_players(profile_id,first_name,last_name,jersey,position,height_in,weight,status,level,team,points,owner_progress) "
            f"values ('{b}','Bo','Two',2,'SG',76,190,'retired','prep','ALB',50,'{prog_b}'::jsonb) returning id"
        )[0]["id"]
        sim = client.query(
            "insert into public.cv2_sims(season,kind,status,scheduled_at) values (2030,'regular','scheduled',now() + interval '1 day') returning id"
        )[0]["id"]

        def as_user(uid):
            client.execute("reset role")
            client.execute(f"select set_config('request.jwt.claim.sub','{uid}',false)")
            client.execute("set role authenticated")

        def expect_err(sql_txt, needle):
            try:
                client.query(sql_txt)
            except Exception as exc:
                assert needle.lower() in str(exc).lower(), f"got {exc}, wanted {needle!r}"
            else:
                raise AssertionError(f"expected error {needle!r} for {sql_txt}")

        # Prove a permitted query fails expect_err (guards against self-catching AssertionError)
        caught_meta = False
        try:
            expect_err("select 1", "expected")
        except AssertionError:
            caught_meta = True
        assert caught_meta, "expect_err must fail on a permitted query"

        # Off mode: cv2_pin_trait refused
        as_user(a)
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},'{pa}')", "closed")

        # Enable trait_loadout_v1
        client.execute("reset role")
        client.execute("update public.cv2_settings set value='true'::jsonb where key='trait_loadout_v1'")
        as_user(a)
        expect_err(f"select public.cv2_pin_trait('bogus',{sim},'{pa}')", "earn bronze")
        expect_err(f"select public.cv2_pin_trait('bucket',{sim},'{pa}')", "earn bronze")
        expect_err(f"select public.cv2_pin_trait('sniper',null,'{pa}')", "reload")
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},null)", "reload")
        expect_err(f"select public.cv2_pin_trait('sniper',{sim + 999},'{pa}')", "already ran")

        r = client.query(f"select public.cv2_pin_trait('sniper',{sim},'{pa}') as r")[0]["r"]
        assert r["pinned_trait"] == "sniper" and r["sim_id"] == sim
        r2 = client.query(f"select public.cv2_pin_trait(null,{sim},'{pa}') as r")[0]["r"]
        assert r2["pinned_trait"] is None
        client.query(f"select public.cv2_pin_trait('general',{sim},'{pa}')")

        # Owner B cannot pin A's player or retired own player (cv2_my_player rejects retired players)
        as_user(b)
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},'{pa}')", "not yours")
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},'{pb}')", "not yours")

        # Anon cannot read private columns or execute cv2_pin_trait
        client.execute("reset role; set role anon")
        expect_err("select pinned_trait from public.cv2_players", "permission denied")
        expect_err("select owner_progress from public.cv2_players", "permission denied")
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},'{pa}')", "permission denied")

        # Running sim refused
        client.execute("reset role")
        client.execute(f"update public.cv2_sims set status = 'running' where id = {sim}")
        as_user(a)
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},'{pa}')", "running")

        # Expired sim refused
        client.execute("reset role")
        client.execute(f"update public.cv2_sims set status = 'scheduled', scheduled_at = now() - interval '1 minute' where id = {sim}")
        as_user(a)
        expect_err(f"select public.cv2_pin_trait('sniper',{sim},'{pa}')", "about to run")

        # Rollback flag to false preserves held pin and leaves SP untouched
        client.execute("reset role")
        client.execute("update public.cv2_settings set value='false'::jsonb where key='trait_loadout_v1'")
        row = client.query(f"select points, pinned_trait from public.cv2_players where id = '{pa}'")[0]
        assert row["points"] == 50 and row["pinned_trait"] == "general"
    finally:
        client.close()


if __name__ == "__main__":
    test_frozen_catalog_bundle_and_policy_grants()
    print("ok test_frozen_catalog_bundle_and_policy_grants")
    test_flag_parsing_rules()
    print("ok test_flag_parsing_rules")
    test_failed_settings_read_aborts_claim_and_retries()
    print("ok test_failed_settings_read_aborts_claim_and_retries")
    test_old_inflight_claim_without_snapshot_uses_legacy()
    print("ok test_old_inflight_claim_without_snapshot_uses_legacy")
    test_off_mode_identity_and_no_public_leak()
    print("ok test_off_mode_identity_and_no_public_leak")
    test_progress_sql_and_pin_rpc_pglite()
    print("ok test_progress_sql_and_pin_rpc_pglite")
