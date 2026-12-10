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
         "height_target": 86, "growth": "normal", "archetype2": "slasher", "nationality": "ng",
         "weight": 190, "build": "wing", "avatar": {"skin": 2}, "answers": {"q1": "a"}, "archetype": "sharpshooter",
         "ratings": ratings, "sliders": {"threes": 1, "physical": -1}}
    p.update(over)
    return p


FULL_AVATAR = {
    "skin": "s17", "face_shape": "heart", "eyes": "happy", "eye_color": "hazel", "brows": "cocky", "nose": "round", "ears": "big",
    "mouth": "guard", "marks": "eyeblack", "face": "smile", "hair": "locknot", "hair_color": "hotpink", "facial_hair": "strapstache",
    "facial_hair_color": "match", "headwear": "tied", "headwear_color": "red", "eyewear": "sport", "earrings": "gold-hoops",
    "chain": "cheese", "undershirt": "tee", "undershirt_color": "black", "sleeve": "both", "sleeve_color": "navy",
    "wristband": "right", "wristband_color": "cheddar", "tape": "left", "leg_sleeve": "left", "leg_sleeve_color": "black",
    "knee_pad": "both", "knee_pad_color": "white", "socks": "tall-stripe", "sock_color": "white", "shoe_style": "laced",
    "shoes": "magenta", "shoe_accent": "lime", "jersey_color": "royal", "number": 0, "height_in": 84, "build": "strong", "pose": "flex",
}


def call(conn, fn, *args):
    marks = ",".join(["%s"] * len(args))
    return conn.execute(f"select public.{fn}({marks})", [psycopg.types.json.Jsonb(a) if isinstance(a, (dict, list)) else a for a in args]).fetchone()[0]


def load_nodes(conn):
    cols = ["id", "kind", "level", "path", "specialty", "cost", "requires", "excludes", "effects", "sort"]
    rows = conn.execute(f"select {', '.join(cols)} from cv2_tree_nodes where active order by sort, id").fetchall()
    return {r[0]: dict(zip(cols, r)) for r in rows}


def pick_nodes(nodes):
    plain = [n for n in nodes.values() if n["kind"] != "signature"]
    pick = {}
    pick["core"] = min((n for n in plain if n["path"] == "core" and n["level"] == "prep" and not n["requires"]
                        and "slider_range" not in n["effects"]), key=lambda n: (n["cost"], n["sort"]))
    pick["path"] = next(n for n in plain if n["level"] == "prep" and n["path"] not in (None, "core") and not n["requires"]
                        and n["effects"].get("slider_range"))
    path = pick["path"]["path"]
    pick["other"] = next(n for n in plain if n["level"] == "prep" and n["path"] not in (None, "core", path) and not n["requires"])
    pair = next((a, nodes[b]) for a in plain if a["level"] == "prep" and a["path"] == path and a["id"] != pick["path"]["id"]
                for b in a["excludes"] if b in nodes and nodes[b]["level"] == "prep" and nodes[b]["path"] == path)
    pick["a"], pick["b"] = pair
    specs = [n for n in plain if n["level"] == "college" and n["specialty"] and n["path"] == path and n["requires"] == [pick["path"]["id"]]]
    pick["spec1"] = specs[0]
    pick["spec2"] = next(n for n in specs if n["specialty"] != specs[0]["specialty"])
    sigs = [n for n in nodes.values() if n["kind"] == "signature"]
    pick["sig_path"] = next(n for n in sigs if n["path"] == path)
    pick["sig_any"] = next(n for n in sigs if n["path"] in ("any", "core"))
    pick["core_slider"] = next((n for n in plain if n["path"] == "core" and n["level"] == "prep" and "slider_range" in n["effects"]), None)
    return pick


def expected_ranges(nodes, owned):
    out = {k: {"lo": -1, "hi": 1} for k in ["threes", "attack_rim", "post_up", "pass_first", "crash_boards", "gamble_defense", "physical"]}
    for nid in owned:
        for style, step in nodes[nid]["effects"].get("slider_range", {}).items():
            out[style]["hi" if step > 0 else "lo"] = 2 if step > 0 else -2
    return out


def buy_requires(conn, nodes, node):
    for req in node["requires"]:
        if req not in call(conn, "cv2_me")["nodes"]:
            buy_requires(conn, nodes, nodes[req])
            call(conn, "cv2_buy_node", req)


def buy_chain(conn, nodes, node):
    buy_requires(conn, nodes, node)
    return call(conn, "cv2_buy_node", node["id"])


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
    check("create_player happy path", p["first_name"] == "Marcus" and p["status"] == "pending" and p["level"] == "prep" and p["slider_ranges"]["threes"] == {"lo": -1, "hi": 1})
    check("create_player normalizes sliders", p["sliders"]["threes"] == 1 and p["sliders"]["pass_first"] == 0)
    check("create_player stores nationality", p.get("nationality") == "NG")
    check("create_player stores dream height, growth and second archetype",
          (p["height_in"], p["height_target"], p["growth"], p["archetype2"]) == (76, 86, "normal", "slasher"), str(p))
    expect_error(conn, "second player refused", "already have a player", "select public.cv2_create_player(%s)", [psycopg.types.json.Jsonb(good_payload())])

    as_user(conn, bob, {"user_name": "bob"})
    bad = [
        ("bad name", "First name", good_payload(first_name="")),
        ("name with digits", "First name", good_payload(first_name="R2D2")),
        ("name with an accent", "First name", good_payload(first_name="Jos\u00e9")),
        ("last name outside ascii", "Last name", good_payload(last_name="\u00d8stergaard")),
        ("jersey 100", "Jersey", good_payload(jersey=100)),
        ("jersey -1", "Jersey", good_payload(jersey=-1)),
        ("bad position", "Position", good_payload(position="XX")),
        ("height over 88", "Height", good_payload(position="PG", height_in=89, height_target=88)),
        ("height under 62", "Height", good_payload(position="C", height_in=61, height_target=70)),
        ("missing dream height", "Dream height", {k: v for k, v in good_payload().items() if k != "height_target"}),
        ("dream height over 88", "Dream height", good_payload(height_target=89)),
        ("dream height under 66", "Dream height", good_payload(height_in=62, height_target=65)),
        ("dream height below height now", "shorter than your height", good_payload(height_in=80, height_target=78)),
        ("bad growth", "Growth must be", good_payload(growth="huge")),
        ("growth that is not text", "Growth must be", good_payload(growth=3)),
        ("archetype2 same as primary", "different from the first", good_payload(archetype="sniper", archetype2="sniper")),
        ("unknown archetype2", "Second archetype", good_payload(archetype2="dunk_god")),
        ("archetype2 with odd characters", "Second archetype", good_payload(archetype2="Sniper!")),
        ("rating too high", "JumpShot", good_payload(ratings={**good_payload()["ratings"], "JumpShot": 95})),
        ("rating missing", "Stamina", good_payload(ratings={k: v for k, v in good_payload()["ratings"].items() if k != "Stamina"})),
        ("rating total too high", "add up", good_payload(ratings={k: 70 for k in good_payload()["ratings"]})),
        ("unknown rating", "Unknown rating", good_payload(ratings={**good_payload()["ratings"], "Dunking": 50})),
        ("slider out of range", "Slider", good_payload(sliders={"threes": 2})),
        ("unknown slider", "Unknown slider", good_payload(sliders={"dribble": 1})),
        ("rating not whole", "whole", good_payload(ratings={**good_payload()["ratings"], "Passing": 50.5})),
        ("avatar that is a list", "Avatar", good_payload(avatar=["s1"])),
        ("avatar with nested data", "Avatar", good_payload(avatar={**FULL_AVATAR, "hair": {"style": "afro"}})),
        ("avatar with a huge value", "Avatar", good_payload(avatar={**FULL_AVATAR, "hair": "x" * 41})),
        ("avatar that is too big", "Avatar", good_payload(avatar={f"k{i}": "y" * 40 for i in range(80)})),
    ]
    for name, needle, payload in bad:
        expect_error(conn, f"create_player refuses {name}", needle, "select public.cv2_create_player(%s)", [psycopg.types.json.Jsonb(payload)])
    check("refused creates leave no rows", conn.execute("select count(*) from cv2_players where profile_id = %s", [bob]).fetchone()[0] == 0)
    body_cases = [
        ("tall guard", good_payload(position="PG", height_in=84, height_target=88, growth="giants", archetype="sniper", archetype2="floor_general"),
         (84, 88, "giants", "floor_general")),
        ("short center", good_payload(position="C", height_in=64, height_target=68, growth="short", archetype="post", archetype2=None),
         (64, 68, "short", None)),
        ("no growth sent", {k: v for k, v in good_payload(height_in=62, height_target=66).items() if k != "growth"},
         (62, 66, "unknown", "slasher")),
    ]
    for name, payload, want in body_cases:
        made = call(conn, "cv2_create_player", payload)
        got = (made["height_in"], made["height_target"], made["growth"], made["archetype2"])
        check(f"create_player accepts {name}", got == want, str(got))
        as_admin(conn)
        conn.execute("delete from cv2_players where id = %s", [made["id"]])
        as_user(conn, bob, {"user_name": "bob"})
    as_admin(conn)
    conn.execute("set role anon")
    try:
        conn.execute("select public.cv2_create_player(%s)", [psycopg.types.json.Jsonb(good_payload())])
        check("anon cannot call create_player", False)
    except psycopg.Error as e:
        check("anon cannot call create_player", isinstance(e, errors.InsufficientPrivilege), str(e))
    as_user(conn, bob, {"user_name": "bob", "email": "b@x.com"})
    pb = call(conn, "cv2_create_player", good_payload(first_name="Bob", jersey=0, position="C", height_in=84, avatar=FULL_AVATAR))
    check("second user can create a player (profile ensured)", pb["jersey"] == 0)
    check("create_player keeps every creator avatar field", pb["avatar"] == FULL_AVATAR, str(pb["avatar"]))
    as_admin(conn)
    conn.execute("select cv2_ledger_add(%s, 50, 'test')", [pb["id"]])
    nodes = load_nodes(conn)
    pk = pick_nodes(nodes)
    path = pk["path"]["path"]
    style, step = next(iter(pk["path"]["effects"]["slider_range"].items()))
    wide = 2 if step > 0 else -2
    as_user(conn, bob)
    expect_error(conn, "requirement not met refused", "earlier skills", "select public.cv2_buy_node(%s)", [pk["a"]["id"]])

    as_admin(conn)
    conn.execute("update cv2_players set status = 'active', team = 'Hawks' where id = %s", [p["id"]])
    expect_buy = lambda name, needle, node: (as_user(conn, alice), expect_error(conn, name, needle, "select public.cv2_buy_node(%s)", [node]))
    expect_buy("buy with no points refused", "you have 0", pk["path"]["id"])
    as_admin(conn)
    conn.execute("select cv2_ledger_add(%s, 5000, 'test', null, null)", [p["id"]])
    as_user(conn, alice)
    r = call(conn, "cv2_buy_node", pk["core"]["id"])
    check("core node buy keeps path empty and charges", r["points"] == 5000 - pk["core"]["cost"] and r["path"] is None, str(r))
    before = r["points"]
    r = call(conn, "cv2_buy_node", pk["path"]["id"])
    want = {"lo": -2, "hi": 1} if wide < 0 else {"lo": -1, "hi": 2}
    check("path node sets path and opens one side of the slider range", r["path"] == path and r["slider_ranges"][style] == want
          and r["points"] == before - pk["path"]["cost"], str(r))
    expect_buy("duplicate buy refused", "already own", pk["path"]["id"])
    expect_buy("other path refused", "cannot be taken" if pk["other"]["id"] in pk["path"]["excludes"] else f"{path} path", pk["other"]["id"])
    expect_buy("unknown node refused", "does not exist", "nope")
    expect_buy("college node at prep refused", "college level", pk["spec1"]["id"])
    if pk["core_slider"]:
        buy_chain(conn, nodes, pk["core_slider"])
    buy_chain(conn, nodes, pk["a"])
    as_user(conn, alice)
    buy_requires(conn, nodes, pk["b"])
    expect_buy("excluded node refused", "cannot be taken", pk["b"]["id"])
    as_admin(conn)
    conn.execute("update cv2_players set level = 'college' where id = %s", [p["id"]])
    as_user(conn, alice)
    r = buy_chain(conn, nodes, pk["spec1"])
    check("specialty node sets specialty", r["specialty"] == pk["spec1"]["specialty"], str(r))
    needle = "cannot be taken" if pk["spec1"]["id"] in pk["spec2"]["excludes"] or pk["spec2"]["id"] in pk["spec1"]["excludes"] else "different specialty"
    buy_requires(conn, nodes, pk["spec2"])
    expect_buy("second specialty refused", needle, pk["spec2"]["id"])
    expect_buy("signature above level refused", "pro level", pk["sig_path"]["id"])
    as_admin(conn)
    conn.execute("update cv2_players set level = 'pro' where id = %s", [p["id"]])
    as_user(conn, alice)
    r = call(conn, "cv2_buy_node", pk["sig_path"]["id"])
    check("signature sets signature", r["signature"] == pk["sig_path"]["id"], str(r))
    expect_buy("second signature refused", "already picked a signature", pk["sig_any"]["id"])
    as_admin(conn)
    conn.execute("update cv2_players set level = 'college' where id = %s", [p["id"]])
    ledger = conn.execute("select count(*), sum(delta) from cv2_point_ledger where player_id = %s", [p["id"]]).fetchone()
    pts = conn.execute("select points from cv2_players where id = %s", [p["id"]]).fetchone()[0]
    check("ledger sums to balance", ledger[1] == pts, f"{ledger} vs {pts}")
    owned_alice = [r[0] for r in conn.execute("select node_id from cv2_player_nodes where player_id = %s", [p["id"]]).fetchall()]
    check("player_nodes ranges match the owned nodes", conn.execute("select slider_ranges from cv2_players where id = %s", [p["id"]]).fetchone()[0]
          == expected_ranges(nodes, owned_alice))

    as_user(conn, alice)
    expect_error(conn, "week refused with no sim", "No sim is scheduled", "select public.cv2_set_week('x', null, null)")
    as_admin(conn)
    sim = conn.execute("insert into cv2_sims (kind, status, scheduled_at) values ('regular', 'scheduled', now() + interval '1 day') returning id").fetchone()[0]
    conn.execute("insert into cv2_challenge_offers (sim_id, player_id, challenge_id, tier, text) values (%s, %s, 'ch1', 'easy', 'Score 10')", [sim, p["id"]])
    conn.execute("update cv2_settings set value = '[\"shooting\",\"defense\"]' where key = 'focus_ids'")
    as_user(conn, alice)
    closed = next(k for k, v in expected_ranges(nodes, owned_alice).items() if v == {"lo": -1, "hi": 1})
    r = call(conn, "cv2_set_week", "shooting", "ch1", {style: wide, closed: 0})
    check("set_week happy path", r["training_focus"] == "shooting" and r["sliders"][style] == wide and r["sliders"][closed] == 0, str(r))
    expect_error(conn, "week refuses unknown focus", "training focus", "select public.cv2_set_week('juggling', null, null)")
    expect_error(conn, "week refuses unoffered challenge", "not offered", "select public.cv2_set_week('shooting', 'ch9', null)")
    expect_error(conn, "week refuses slider past range", "can only go", "select public.cv2_set_week('shooting', null, %s)", [psycopg.types.json.Jsonb({closed: 2})])
    expect_error(conn, "week refuses the closed side", "can only go", "select public.cv2_set_week('shooting', null, %s)", [psycopg.types.json.Jsonb({style: -wide})])
    expect_error(conn, "week refuses unknown slider", "Unknown slider", "select public.cv2_set_week('shooting', null, %s)", [psycopg.types.json.Jsonb({"foo": 1})])
    r = call(conn, "cv2_set_week", "defense", None, None)
    check("set_week keeps sliders when none sent", r["sliders"][style] == good_payload()["sliders"].get(style, 0) and r["challenge_id"] is None, str(r))
    as_admin(conn)
    conn.execute("update cv2_sims set scheduled_at = now() - interval '1 minute' where id = %s", [sim])
    as_user(conn, alice)
    expect_error(conn, "week locked when sim is due", "about to run", "select public.cv2_set_week('shooting', null, null)")
    as_admin(conn)
    conn.execute("update cv2_sims set scheduled_at = now() + interval '1 day' where id = %s", [sim])

    conn.execute("update cv2_sims set seq = 7 where id = %s", [sim])
    deal = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, title, options, dealt_sim_id, deadline_seq)
        values (%s, 'c1', 'Pick', %s, %s, 7) returning id""", [p["id"], psycopg.types.json.Jsonb([{"id": "a", "label": "Yes"}, {"id": "b", "label": "No"}]), sim]).fetchone()[0]
    as_user(conn, bob)
    expect_error(conn, "card of another player refused", "not yours", "select public.cv2_answer_card(%s, 'a')", [deal])
    as_user(conn, alice)
    expect_error(conn, "card refuses bad option", "not one of the options", "select public.cv2_answer_card(%s, 'z')", [deal])
    r = call(conn, "cv2_answer_card", deal, "b")
    check("answer_card happy path on the deadline sim", r["answer"] == "b")
    expect_error(conn, "card cannot be answered twice", "already answered", "select public.cv2_answer_card(%s, 'a')", [deal])
    as_admin(conn)
    d2 = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, options, deadline_seq) values (%s, 'c2', %s, 6) returning id""",
                      [p["id"], psycopg.types.json.Jsonb([{"id": "a"}])]).fetchone()[0]
    as_user(conn, alice)
    expect_error(conn, "card past its deadline sim number is refused", "expired", "select public.cv2_answer_card(%s, 'a')", [d2])
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'done' where id = %s", [sim])
    d3 = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, options, deadline_seq) values (%s, 'c3', %s, 9) returning id""",
                      [p["id"], psycopg.types.json.Jsonb([{"id": "a"}])]).fetchone()[0]
    as_user(conn, alice)
    expect_error(conn, "card with no sim scheduled is refused", "expired", "select public.cv2_answer_card(%s, 'a')", [d3])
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

    as_admin(conn)
    c1 = conn.execute("insert into cv2_contract_offers (player_id, season, team, salary, years, sim_id) values (%s, 2030, 'Bulls', 9000000, 3, %s) returning id", [p["id"], sim]).fetchone()[0]
    c2 = conn.execute("insert into cv2_contract_offers (player_id, season, team, salary, years, sim_id) values (%s, 2030, 'Hawks', 7000000, 4, %s) returning id", [p["id"], sim]).fetchone()[0]
    as_user(conn, bob)
    expect_error(conn, "contract offer of another player refused", "not yours", "select public.cv2_pick_contract(%s)", [c1])
    as_user(conn, alice)
    r = call(conn, "cv2_pick_contract", c1)
    r = call(conn, "cv2_pick_contract", c2)
    check("pick_contract can change its mind", r["team"] == "Hawks" and r["years"] == 4)
    st = dict(conn.execute("select team, status from cv2_contract_offers where player_id = %s", [p["id"]]).fetchall())
    pick = conn.execute("select contract_pick from cv2_players where id = %s", [p["id"]]).fetchone()[0]
    check("one contract picked at a time", st == {"Bulls": "offered", "Hawks": "picked"} and pick == {"season": 2030, "team": "Hawks"})
    me = call(conn, "cv2_me")
    check("me lists contract offers", [o["team"] for o in me["contract_offers"]] == ["Bulls", "Hawks"])

    as_user(conn, alice)
    expect_error(conn, "respec refused outside window", "short time", "select public.cv2_respec()")
    as_admin(conn)
    conn.execute("update cv2_players set respec_until = now() + interval '2 days' where id = %s", [p["id"]])
    conn.execute("update cv2_players set level = 'college' where id = %s", [p["id"]])
    before = conn.execute("select points from cv2_players where id = %s", [p["id"]]).fetchone()[0]
    owned_now = [r[0] for r in conn.execute("select node_id from cv2_player_nodes where player_id = %s", [p["id"]]).fetchall()]
    dropped = [n for n in owned_now if nodes[n]["path"] != "core" or nodes[n]["kind"] != "node"]
    kept = [n for n in owned_now if n not in dropped]
    spent = sum(nodes[n]["cost"] for n in dropped)
    cost = conn.execute("select (value ->> 'college')::int from cv2_settings where key = 'respec_cost'").fetchone()[0]
    as_user(conn, alice)
    r = call(conn, "cv2_respec")
    check("respec refunds path nodes and charges cost", r["refunded"] == spent and r["points"] == before + spent - cost, str(r))
    me = call(conn, "cv2_me")
    check("respec keeps core nodes", sorted(me["nodes"]) == sorted(kept) and pk["core"]["id"] in me["nodes"], str(me["nodes"]))
    check("respec refunds path picks from every level", {nodes[n]["level"] for n in dropped} >= {"prep", "college"}, str(dropped))
    sys.path.insert(0, str(HERE.parents[1] / "engine"))
    from cv.season.tree import is_path_node
    engine_drop = [n for n in owned_now if is_path_node(nodes[n])]
    check("engine respec drops exactly what cv2_respec drops", sorted(engine_drop) == sorted(dropped), str(engine_drop))
    check("respec clears path, specialty, signature", me["player"]["path"] is None and me["player"]["specialty"] is None and me["player"]["signature"] is None)
    check("respec recomputes slider ranges from kept nodes", me["player"]["slider_ranges"] == expected_ranges(nodes, kept), str(me["player"]["slider_ranges"]))
    check("respec clamps sliders", all(me["player"]["slider_ranges"][k]["lo"] <= v <= me["player"]["slider_ranges"][k]["hi"]
                                       for k, v in {**me["player"]["sliders"], **me["week"]["sliders"]}.items()), str(me["week"]))
    expect_error(conn, "respec only once per window", "short time", "select public.cv2_respec()")

    check("cv2_me returns player and next sim", me["player"]["id"] == p["id"] and me["next_sim"]["id"] == sim and len(me["ledger"]) > 0)
    check("cv2_me returns last_focus, ratings_prev, public_id", all(k in me["player"] for k in ("last_focus", "ratings_prev", "public_id")), str(list(me["player"])))
    check("cv2_me returns dream height, growth and second archetype",
          (me["player"]["height_target"], me["player"]["growth"], me["player"]["archetype2"]) == (86, "normal", "slasher"), str(me["player"]))

    as_admin(conn)
    conn.execute("update cv2_players set public_id = 'p_abcd1234', last_focus = 'shooting', ratings_prev = %s where id = %s",
                 [psycopg.types.json.Jsonb({"JumpShot": 49}), p["id"]])
    as_user(conn, alice)
    pl = call(conn, "cv2_me")["player"]
    check("cv2_me carries the engine-filled fields", (pl["public_id"], pl["last_focus"], pl["ratings_prev"]) == ("p_abcd1234", "shooting", {"JumpShot": 49}), str(pl))
    expect_error(conn, "declare refused outside the window", "not open", "select public.cv2_declare_early(true)")
    as_admin(conn)
    conn.execute("update cv2_sims set kind = 'offseason' where id = %s", [sim])
    as_user(conn, alice)
    check("declare window flag in cv2_me", call(conn, "cv2_me")["declare_open"] is True)
    check("declare early works for a college player in the window", call(conn, "cv2_declare_early", True)["declare_early"] is True
          and call(conn, "cv2_me")["player"]["declare_early"] is True)
    check("declare early can be taken back", call(conn, "cv2_declare_early", False)["declare_early"] is False)
    as_user(conn, bob)
    expect_error(conn, "declare refused for a prep player", "college", "select public.cv2_declare_early(true)")
    as_admin(conn)
    conn.execute("update cv2_sims set kind = 'regular' where id = %s", [sim])
    conn.execute("update cv2_players set level = 'pro' where id = %s", [pb["id"]])
    conn.execute("select cv2_ledger_add(%s, 1000, 'test')", [pb["id"]])
    as_user(conn, bob)
    r = call(conn, "cv2_buy_node", pk["sig_any"]["id"])
    check("a signature for any path is buyable with no path", r["signature"] == pk["sig_any"]["id"] and r["path"] is None, str(r))

    as_user(conn, bob)
    n = conn.execute("select count(*) from cv2_point_ledger where player_id = %s", [p["id"]]).fetchone()[0]
    check("user cannot see another player's ledger", n == 0, str(n))
    n = conn.execute("select count(*) from cv2_choice_card_deals").fetchone()[0]
    check("user sees only own deals", n == 0)
    n = conn.execute("select count(*) from cv2_players").fetchone()[0]
    check("user sees own pending plus others active", n == 2, str(n))

    as_admin(conn)
    conn.execute("create or replace function public.cv2_zz_probe() returns int language sql as 'select 1'")
    conn.execute("set role anon")
    try:
        conn.execute("select public.cv2_zz_probe()")
        check("a new function is not executable by anon by default", False)
    except errors.InsufficientPrivilege:
        check("a new function is not executable by anon by default", True)
    as_admin(conn)
    conn.execute("drop function public.cv2_zz_probe()")
    conn.execute("set role anon")
    n = conn.execute("select count(*) from cv2_players").fetchone()[0]
    check("anon sees only non-pending players", n == 1, str(n))
    n = conn.execute("select count(*) from cv2_tree_nodes").fetchone()[0]
    check("anon reads tree nodes", n > 0)
    check("anon reads display names", conn.execute("select count(display_name) from cv2_profiles").fetchone()[0] >= 1)
    for sql, name in [("select ratings from cv2_players", "anon cannot read ratings"),
                      ("select answers from cv2_players", "anon cannot read interview answers"),
                      ("select points from cv2_players", "anon cannot read points"),
                      ("select * from cv2_point_ledger", "anon cannot read ledger"),
                      ("select * from cv2_player_week", "anon cannot read weeks"),
                      ("select discord_username from cv2_profiles", "anon cannot read discord usernames")]:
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
