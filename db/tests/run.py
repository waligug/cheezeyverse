#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psycopg
from psycopg import errors

HERE = Path(__file__).resolve().parent
DB = HERE.parent
BIN = Path(os.environ.get("PG_BIN", "/usr/lib/postgresql/16/bin"))
PORT = os.environ.get("CV_TEST_PORT", "54329")
RESULTS = {"ok": 0, "fail": 0}


def start_cluster():
    data = Path(tempfile.mkdtemp(prefix="cvpg_"))
    run_as = []
    if os.geteuid() == 0:
        subprocess.run(["chown", "postgres", str(data)], check=True)
        run_as = ["su", "postgres", "-c"]

    def sh(cmd):
        if run_as:
            subprocess.run(run_as + [cmd], check=True, stdout=subprocess.DEVNULL)
        else:
            subprocess.run(cmd, shell=True, check=True, stdout=subprocess.DEVNULL)

    sh(f"{BIN}/initdb -D {data}/d -A trust -U postgres")
    sh(f"{BIN}/pg_ctl -D {data}/d -o '-p {PORT} -k {data} -c listen_addresses=' -w -l {data}/log start")
    return data, sh


def apply(conn, *files):
    for name in files:
        conn.execute((DB / name).read_text(encoding="utf-8") if not isinstance(name, Path) else name.read_text(encoding="utf-8"))


def check(name, cond, extra=""):
    RESULTS["ok" if cond else "fail"] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))


def expect_error(conn, name, needle, sql, params=None):
    try:
        conn.execute(sql, params)
    except errors.RaiseException as e:
        msg = str(e)
        check(name, needle.lower() in msg.lower(), msg)
        return
    except psycopg.Error as e:
        check(name, False, f"unexpected {type(e).__name__}: {e}")
        return
    check(name, False, "no error raised")


def as_user(conn, uid, meta=None):
    conn.execute("reset role")
    conn.execute("select set_config('request.jwt.claim.sub', %s, false)", [uid])
    claims = json.dumps({"sub": uid, "user_metadata": meta or {}})
    conn.execute("select set_config('request.jwt.claims', %s, false)", [claims])
    conn.execute("set role authenticated")


def as_admin(conn):
    conn.execute("reset role")
    conn.execute("select set_config('request.jwt.claim.sub', '', false)")


def good_payload(**over):
    ratings = {k: 50 for k in ["InsideScoring", "JumpShot", "FtShot", "3pShot", "Handling", "Passing", "Quickness",
               "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping", "Strength", "Stamina"]}
    p = {"first_name": "Marcus", "last_name": "Cheezey-Jones", "jersey": 7, "position": "SG", "height_in": 76,
         "weight": 190, "build": "wing", "avatar": {"skin": 2}, "answers": {"q1": "a"}, "archetype": "sharpshooter",
         "ratings": ratings, "sliders": {"threes": 1, "physical": -1}}
    p.update(over)
    return p


def call(conn, fn, *args):
    marks = ",".join(["%s"] * len(args))
    return conn.execute(f"select public.{fn}({marks})", [psycopg.types.json.Jsonb(a) if isinstance(a, (dict, list)) else a for a in args]).fetchone()[0]


def main():
    data, sh = start_cluster()
    try:
        conn = psycopg.connect(f"host={data} port={PORT} user=postgres dbname=postgres", autocommit=True)
        fixture = HERE / "tree_fixture.json"
        tree = DB.parent / "game" / "tree.json"
        src = tree if tree.exists() and "--fixture" not in sys.argv else fixture
        print("tree source:", src)
        subprocess.run([sys.executable, str(DB / "seed_tree.py"), str(src), str(data / "seed.sql")], check=True)
        conn.execute((HERE / "auth_stub.sql").read_text())
        for _ in range(2):
            apply(conn, "schema.sql", "functions.sql", "policies.sql")
            conn.execute((data / "seed.sql").read_text())
        check("schema, functions, policies, seed apply twice", True)
        run_tests(conn, src is fixture)
        run_admin_tests(conn)
        conn.close()
    finally:
        sh(f"{BIN}/pg_ctl -D {data}/d -m immediate stop")
        shutil.rmtree(data, ignore_errors=True)
    print(f"\n{RESULTS['ok']} passed, {RESULTS['fail']} failed")
    sys.exit(1 if RESULTS["fail"] else 0)


def run_tests(conn, fixture):
    alice = "00000000-0000-0000-0000-00000000000a"
    bob = "00000000-0000-0000-0000-00000000000b"
    carol = "00000000-0000-0000-0000-00000000000c"
    conn.execute("insert into auth.users (id, email, raw_user_meta_data) values (%s, 'a@x.com', %s)",
                 [alice, psycopg.types.json.Jsonb({"user_name": "alice", "custom_claims": {"global_name": ""}, "full_name": "Alice A", "avatar_url": "http://x/a.png"})])
    row = conn.execute("select discord_username, display_name, avatar_url from cv2_profiles where id = %s", [alice]).fetchone()
    check("auth trigger builds profile from discord metadata", row == ("alice", "Alice A", "http://x/a.png"), str(row))
    conn.execute("insert into auth.users (id, email) values (%s, 'b@x.com')", [bob])

    as_user(conn, alice)
    p = call(conn, "cv2_create_player", good_payload())
    check("create_player happy path", p["first_name"] == "Marcus" and p["status"] == "pending" and p["level"] == "prep" and p["slider_ranges"]["threes"] == 1)
    check("create_player normalizes sliders", p["sliders"]["threes"] == 1 and p["sliders"]["pass_first"] == 0)
    expect_error(conn, "second player refused", "already have a player", "select public.cv2_create_player(%s)", [psycopg.types.json.Jsonb(good_payload())])

    as_user(conn, bob, {"user_name": "bob"})
    bad = [
        ("bad name", "First name", good_payload(first_name="")),
        ("name with digits", "First name", good_payload(first_name="R2D2")),
        ("jersey 100", "Jersey", good_payload(jersey=100)),
        ("jersey -1", "Jersey", good_payload(jersey=-1)),
        ("bad position", "Position", good_payload(position="XX")),
        ("too tall for PG", "Height", good_payload(position="PG", height_in=90)),
        ("too short for C", "Height", good_payload(position="C", height_in=70)),
        ("rating too high", "JumpShot", good_payload(ratings={**good_payload()["ratings"], "JumpShot": 95})),
        ("rating missing", "Stamina", good_payload(ratings={k: v for k, v in good_payload()["ratings"].items() if k != "Stamina"})),
        ("rating total too high", "add up", good_payload(ratings={k: 70 for k in good_payload()["ratings"]})),
        ("unknown rating", "Unknown rating", good_payload(ratings={**good_payload()["ratings"], "Dunking": 50})),
        ("slider out of range", "Slider", good_payload(sliders={"threes": 2})),
        ("unknown slider", "Unknown slider", good_payload(sliders={"dribble": 1})),
        ("rating not whole", "whole", good_payload(ratings={**good_payload()["ratings"], "Passing": 50.5})),
    ]
    for name, needle, payload in bad:
        expect_error(conn, f"create_player refuses {name}", needle, "select public.cv2_create_player(%s)", [psycopg.types.json.Jsonb(payload)])
    check("refused creates leave no rows", conn.execute("select count(*) from cv2_players where profile_id = %s", [bob]).fetchone()[0] == 0)
    as_admin(conn)
    conn.execute("set role anon")
    try:
        conn.execute("select public.cv2_create_player(%s)", [psycopg.types.json.Jsonb(good_payload())])
        check("anon cannot call create_player", False)
    except psycopg.Error as e:
        check("anon cannot call create_player", isinstance(e, errors.InsufficientPrivilege), str(e))
    as_user(conn, bob, {"user_name": "bob", "email": "b@x.com"})
    pb = call(conn, "cv2_create_player", good_payload(first_name="Bob", jersey=0, position="C", height_in=84))
    check("second user can create a player (profile ensured)", pb["jersey"] == 0)
    as_admin(conn)
    conn.execute("select cv2_ledger_add(%s, 50, 'test')", [pb["id"]])
    as_user(conn, bob)
    expect_error(conn, "requirement not met refused", "earlier skills", "select public.cv2_buy_node('shooter.p.01')")

    as_admin(conn)
    conn.execute("update cv2_players set status = 'active', team = 'Hawks' where id = %s", [p["id"]])
    expect_buy = lambda name, needle, node: (as_user(conn, alice), expect_error(conn, name, needle, "select public.cv2_buy_node(%s)", [node]))
    expect_buy("buy with no points refused", "you have 0", "shooter.p.00")
    as_admin(conn)
    conn.execute("select cv2_ledger_add(%s, 30, 'test', null, null)", [p["id"]])
    as_user(conn, alice)
    r = call(conn, "cv2_buy_node", "core.p.01")
    check("core node buy keeps path empty and charges", r["points"] == 28 and r["path"] is None)
    r = call(conn, "cv2_buy_node", "shooter.p.00")
    check("path node sets path and widens slider range", r["path"] == "shooter" and r["slider_ranges"]["threes"] == 2 and r["points"] == 24, str(r))
    expect_buy("duplicate buy refused", "already own", "shooter.p.00")
    expect_buy("other path refused", "shooter path", "slasher.p.00")
    expect_buy("unknown node refused", "does not exist", "nope")
    expect_buy("college node at prep refused", "college level", "shooter.c.sniper")
    call(conn, "cv2_buy_node", "shooter.p.01")
    expect_buy("excluded node refused", "cannot be taken", "shooter.p.02")
    as_admin(conn)
    conn.execute("update cv2_players set level = 'college' where id = %s", [p["id"]])
    as_user(conn, alice)
    r = call(conn, "cv2_buy_node", "shooter.c.sniper")
    check("specialty node sets specialty", r["specialty"] == "shooter.sniper" and r["points"] == 12, str(r))
    expect_buy("second specialty refused", "different specialty", "shooter.c.mover")
    expect_buy("signature above level refused", "pro level", "sig.deep-range")
    as_admin(conn)
    conn.execute("update cv2_players set level = 'pro' where id = %s", [p["id"]])
    as_user(conn, alice)
    r = call(conn, "cv2_buy_node", "sig.deep-range")
    check("signature sets signature", r["signature"] == "sig.deep-range")
    expect_buy("second signature refused", "already picked a signature", "sig.anywhere")
    as_admin(conn)
    conn.execute("update cv2_players set level = 'college' where id = %s", [p["id"]])
    ledger = conn.execute("select count(*), sum(delta) from cv2_point_ledger where player_id = %s", [p["id"]]).fetchone()
    pts = conn.execute("select points from cv2_players where id = %s", [p["id"]]).fetchone()[0]
    check("ledger sums to balance", ledger[1] == pts, f"{ledger} vs {pts}")

    as_user(conn, alice)
    expect_error(conn, "week refused with no sim", "No sim is scheduled", "select public.cv2_set_week('x', null, null)")
    as_admin(conn)
    sim = conn.execute("insert into cv2_sims (kind, status, scheduled_at) values ('regular', 'scheduled', now() + interval '1 day') returning id").fetchone()[0]
    conn.execute("insert into cv2_challenge_offers (sim_id, player_id, challenge_id, tier, text) values (%s, %s, 'ch1', 'easy', 'Score 10')", [sim, p["id"]])
    conn.execute("update cv2_settings set value = '[\"shooting\",\"defense\"]' where key = 'focus_ids'")
    as_user(conn, alice)
    r = call(conn, "cv2_set_week", "shooting", "ch1", {"threes": 2, "physical": 0})
    check("set_week happy path", r["training_focus"] == "shooting" and r["sliders"]["threes"] == 2 and r["sliders"]["physical"] == 0, str(r))
    expect_error(conn, "week refuses unknown focus", "training focus", "select public.cv2_set_week('juggling', null, null)")
    expect_error(conn, "week refuses unoffered challenge", "not offered", "select public.cv2_set_week('shooting', 'ch9', null)")
    expect_error(conn, "week refuses slider past range", "can only go", "select public.cv2_set_week('shooting', null, %s)", [psycopg.types.json.Jsonb({"physical": 2})])
    expect_error(conn, "week refuses unknown slider", "Unknown slider", "select public.cv2_set_week('shooting', null, %s)", [psycopg.types.json.Jsonb({"foo": 1})])
    r = call(conn, "cv2_set_week", "defense", None, None)
    check("set_week keeps sliders when none sent", r["sliders"]["threes"] == 1 and r["challenge_id"] is None, str(r))
    as_admin(conn)
    conn.execute("update cv2_sims set scheduled_at = now() - interval '1 minute' where id = %s", [sim])
    as_user(conn, alice)
    expect_error(conn, "week locked when sim is due", "about to run", "select public.cv2_set_week('shooting', null, null)")
    as_admin(conn)
    conn.execute("update cv2_sims set scheduled_at = now() + interval '1 day' where id = %s", [sim])

    deal = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, title, options, dealt_sim_id, deadline_sim_id)
        values (%s, 'c1', 'Pick', %s, %s, %s) returning id""", [p["id"], psycopg.types.json.Jsonb([{"id": "a", "label": "Yes"}, {"id": "b", "label": "No"}]), sim, sim]).fetchone()[0]
    as_user(conn, bob)
    expect_error(conn, "card of another player refused", "not yours", "select public.cv2_answer_card(%s, 'a')", [deal])
    as_user(conn, alice)
    expect_error(conn, "card refuses bad option", "not one of the options", "select public.cv2_answer_card(%s, 'z')", [deal])
    r = call(conn, "cv2_answer_card", deal, "b")
    check("answer_card happy path", r["answer"] == "b")
    expect_error(conn, "card cannot be answered twice", "already answered", "select public.cv2_answer_card(%s, 'a')", [deal])
    as_admin(conn)
    d2 = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, options, deadline_sim_id) values (%s, 'c2', %s, %s) returning id""",
                      [p["id"], psycopg.types.json.Jsonb([{"id": "a"}]), sim]).fetchone()[0]
    conn.execute("update cv2_sims set status = 'done' where id = %s", [sim])
    as_user(conn, alice)
    expect_error(conn, "expired card refused", "expired", "select public.cv2_answer_card(%s, 'a')", [d2])
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'scheduled' where id = %s", [sim])

    as_admin(conn)
    conn.execute("update cv2_players set level = 'prep' where id = %s", [p["id"]])
    offer = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, 'State', %s) returning id", [p["id"], sim]).fetchone()[0]
    other = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, 'Tech', %s) returning id", [p["id"], sim]).fetchone()[0]
    as_user(conn, bob)
    expect_error(conn, "college offer of another player refused", "not yours", "select public.cv2_pick_college(%s)", [offer])
    as_user(conn, alice)
    r = call(conn, "cv2_pick_college", offer)
    check("pick_college happy path", r["team"] == "State")
    st = conn.execute("select status from cv2_college_offers where id = %s", [other]).fetchone()[0]
    check("other offers declined", st == "declined")
    expect_error(conn, "second pick refused", "no longer open", "select public.cv2_pick_college(%s)", [other])

    as_user(conn, alice)
    expect_error(conn, "respec refused outside window", "short time", "select public.cv2_respec()")
    as_admin(conn)
    conn.execute("update cv2_players set respec_until = now() + interval '2 days' where id = %s", [p["id"]])
    conn.execute("update cv2_players set level = 'college' where id = %s", [p["id"]])
    before = conn.execute("select points from cv2_players where id = %s", [p["id"]]).fetchone()[0]
    spent = conn.execute("select sum(cost_paid) from cv2_player_nodes where player_id = %s", [p["id"]]).fetchone()[0]
    as_user(conn, alice)
    r = call(conn, "cv2_respec")
    cost = 10 if fixture else r["cost"]
    check("respec refunds nodes and charges cost", r["refunded"] == spent and r["points"] == before + spent - cost, str(r))
    me = call(conn, "cv2_me")
    check("respec clears path, nodes, specialty, signature", me["player"]["path"] is None and me["nodes"] == [] and me["player"]["signature"] is None)
    check("respec resets slider ranges and clamps sliders", me["player"]["slider_ranges"]["threes"] == 1 and me["week"]["sliders"]["threes"] <= 1, str(me["week"]))
    expect_error(conn, "respec only once per window", "short time", "select public.cv2_respec()")

    check("cv2_me returns player and next sim", me["player"]["id"] == p["id"] and me["next_sim"]["id"] == sim and len(me["ledger"]) > 0)

    as_user(conn, bob)
    n = conn.execute("select count(*) from cv2_point_ledger where player_id = %s", [p["id"]]).fetchone()[0]
    check("user cannot see another player's ledger", n == 0, str(n))
    n = conn.execute("select count(*) from cv2_choice_card_deals").fetchone()[0]
    check("user sees only own deals", n == 0)
    n = conn.execute("select count(*) from cv2_players").fetchone()[0]
    check("user sees own pending plus others active", n == 2, str(n))

    as_admin(conn)
    conn.execute("set role anon")
    n = conn.execute("select count(*) from cv2_players").fetchone()[0]
    check("anon sees only non-pending players", n == 1, str(n))
    n = conn.execute("select count(*) from cv2_tree_nodes").fetchone()[0]
    check("anon reads tree nodes", n > 0)
    for sql, name in [("select ratings from cv2_players", "anon cannot read ratings"),
                      ("select answers from cv2_players", "anon cannot read interview answers"),
                      ("select points from cv2_players", "anon cannot read points"),
                      ("select * from cv2_point_ledger", "anon cannot read ledger"),
                      ("select * from cv2_player_week", "anon cannot read weeks")]:
        try:
            conn.execute(sql)
            check(name, False)
        except errors.InsufficientPrivilege:
            check(name, True)
    for sql, name in [("update cv2_players set points = 999", "anon cannot write players"),
                      ("insert into cv2_news (headline) values ('x')", "anon cannot write news")]:
        try:
            conn.execute(sql)
            check(name, False)
        except errors.InsufficientPrivilege:
            check(name, True)
    as_user(conn, alice)
    for sql, name in [("update cv2_players set points = 999", "user cannot write points directly"),
                      ("insert into cv2_player_week (player_id, sim_id) values (gen_random_uuid(), 1)", "user cannot write player_week directly"),
                      ("select public.cv2_ledger_add(gen_random_uuid(), 100, 'x')", "user cannot call ledger_add")]:
        try:
            conn.execute(sql)
            check(name, False)
        except errors.InsufficientPrivilege:
            check(name, True)

    conn.execute("reset role")
    conn.execute("set role service_role")
    check("service role can write", conn.execute("update cv2_players set team = 'Hawks' where id = %s returning 1", [p["id"]]).fetchone() is not None)
    conn.execute("reset role")


def run_admin_tests(conn):
    alice = "00000000-0000-0000-0000-00000000000a"
    bob = "00000000-0000-0000-0000-00000000000b"
    as_admin(conn)
    col = conn.execute("select data_type from information_schema.columns where table_name = 'cv2_profiles' and column_name = 'is_admin'").fetchone()
    check("profiles have is_admin", col == ("boolean",), str(col))
    as_user(conn, bob)
    expect_error(conn, "admin status refused for non-admin", "Only admins", "select public.cv2_admin_status()")
    expect_error(conn, "admin set refused for non-admin", "Only admins", "select public.cv2_admin_set('sims_paused', 'true'::jsonb)")
    as_admin(conn)
    conn.execute("set role anon")
    try:
        conn.execute("select public.cv2_admin_status()")
        check("anon cannot call admin status", False)
    except psycopg.Error as e:
        check("anon cannot call admin status", isinstance(e, errors.InsufficientPrivilege), str(e))
    as_admin(conn)
    conn.execute("update cv2_profiles set is_admin = true where id = %s", [alice])
    as_user(conn, alice)
    st = call(conn, "cv2_admin_status")
    check("admin status defaults to not paused", st["sims_paused"] is False and st["run_now_requested"] is None and isinstance(st["recent_sims"], list), str(st))
    st = conn.execute("select public.cv2_admin_set('sims_paused', 'true'::jsonb)").fetchone()[0]
    check("admin can pause", st["sims_paused"] is True)
    st = conn.execute("select public.cv2_admin_set('sims_paused', 'false'::jsonb)").fetchone()[0]
    check("admin can resume", st["sims_paused"] is False)
    st = conn.execute("select public.cv2_admin_set('run_now_requested', %s)", [psycopg.types.json.Jsonb("2026-12-09T20:00:00Z")]).fetchone()[0]
    check("admin can request a run", st["run_now_requested"] is not None and st["run_now_requested"].startswith("2026-12-09"), str(st))
    st = conn.execute("select public.cv2_admin_set('run_now_requested', 'null'::jsonb)").fetchone()[0]
    check("run request can be cleared", st["run_now_requested"] is None, str(st))
    expect_error(conn, "admin set refuses unknown key", "cannot change", "select public.cv2_admin_set('respec_cost', '1'::jsonb)")
    expect_error(conn, "admin set refuses non-boolean pause", "true or false", "select public.cv2_admin_set('sims_paused', '\"yes\"'::jsonb)")
    expect_error(conn, "admin set refuses bad time", "must be a time", "select public.cv2_admin_set('run_now_requested', '\"soon\"'::jsonb)")
    as_admin(conn)
    row = conn.execute("select value from cv2_settings where key = 'sims_paused'").fetchone()
    check("pause is stored in settings for the engine", row == (False,), str(row))
    conn.execute("set role anon")
    try:
        conn.execute("select is_admin from cv2_profiles")
        check("anon cannot read is_admin", False)
    except errors.InsufficientPrivilege:
        check("anon cannot read is_admin", True)
    conn.execute("reset role")


if __name__ == "__main__":
    main()
