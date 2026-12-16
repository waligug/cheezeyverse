#!/usr/bin/env python3
"""The live upgrade path. Builds one database from the current files and one from the live branch (CV_BASE_REF, default
v2) plus the newer migrations pasted twice, then compares every cv2_ function body and grant, table column and trigger,
checks what the windows migration did to old rows, and runs the window tests on the upgraded database.
Needs a server: CV_TEST_DSN=postgresql://postgres@localhost:5432/postgres python db/tests/migrations_check.py"""
import os
import subprocess
import sys
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
DB = HERE.parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402
from windows_tests import run_review4_tests, run_review5_tests, run_review6_tests, run_review7_tests, run_windows_tests  # noqa: E402

BASE = os.environ.get("CV_BASE_REF", "v2")
NEWER = ["2026-12-17-summer.sql", "2026-12-18-windows.sql"]
OLD_PLAYER = "00000000-0000-0000-0000-0000000008a1"
EARLY_BIRD = "00000000-0000-0000-0000-0000000008a2"


def database(dsn, name):
    admin = psycopg.connect(dsn, autocommit=True)
    admin.execute(f"drop database if exists {name} with (force)")
    admin.execute(f"create database {name}")
    admin.close()
    return psycopg.connect(psycopg.conninfo.make_conninfo(dsn, dbname=name), autocommit=True)


def base_file(name):
    return subprocess.run(["git", "-C", str(DB.parent), "show", f"{BASE}:db/{name}"], check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout


def shape(conn):
    funcs = conn.execute("""select p.oid::regprocedure::text, pg_get_functiondef(p.oid),
        coalesce((select array_agg(a::text order by a::text) from unnest(p.proacl) a), '{}')
        from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname like 'cv2\\_%'""").fetchall()
    cols = conn.execute("""select table_name, column_name, data_type, coalesce(column_default, '') from information_schema.columns
        where table_schema = 'public' and table_name like 'cv2\\_%'""").fetchall()
    trig = conn.execute("""select c.relname, t.tgname, pg_get_triggerdef(t.oid) from pg_trigger t join pg_class c on c.oid = t.tgrelid
        where not t.tgisinternal and c.relname like 'cv2\\_%'""").fetchall()
    idx = conn.execute("select tablename, indexdef from pg_indexes where schemaname = 'public' and tablename like 'cv2\\_%'").fetchall()
    return ({f: (body.replace("\r", ""), acl) for f, body, acl in funcs}, set(cols), set(trig) | set(idx))


def legacy_rows(conn):
    """Rows the live database can hold today: offers from a finished season, an offer with no sim, this season's offers."""
    conn.execute("insert into auth.users (id, email) values (%s, 'old@x.com'), (%s, 'bird@x.com')", [OLD_PLAYER, EARLY_BIRD])
    pid = conn.execute("""insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight,
        status, level, team) values (%s, 'Old', 'Timer', 4, 'PG', 74, 180, 'active', 'pro', 'ALB') returning id""",
                       [OLD_PLAYER]).fetchone()[0]
    s30 = conn.execute("insert into cv2_sims (season, kind, status, seq) values (2030, 'regular', 'done', 1) returning id").fetchone()[0]
    conn.execute("insert into cv2_sims (season, kind, status, seq) values (2030, 'offseason', 'done', 2)")
    s31 = conn.execute("insert into cv2_sims (season, kind, status, seq) values (2031, 'regular', 'done', 3) returning id").fetchone()[0]
    conn.execute("insert into cv2_sims (season, kind, status, seq, scheduled_at) values (2031, 'offseason', 'scheduled', 4, now() + interval '1 day')")
    ids = {}
    for key, team, sim in (("old", "OLD", s30), ("orphan", "ORF", None), ("now", "NOW", s31)):
        ids[key] = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, %s, %s) returning id",
                                [pid, team, sim]).fetchone()[0]
    for key, season, status in (("k_old", 2030, "offered"), ("k_picked", 2030, "picked"), ("k_now", 2031, "offered")):
        ids[key] = conn.execute("""insert into cv2_contract_offers (player_id, season, team, salary, years, status)
            values (%s, %s, %s, 1000000, 2, %s) returning id""", [pid, season, key.upper(), status]).fetchone()[0]
    ids["declared"] = conn.execute("""insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in,
        weight, status, level, team, declare_early) values (%s, 'Early', 'Bird', 5, 'PG', 74, 180, 'active', 'college', 'ALB', true)
        returning id""", [EARLY_BIRD]).fetchone()[0]
    return pid, ids


def main():
    dsn = os.environ.get("CV_TEST_DSN")
    if not dsn:
        sys.exit("set CV_TEST_DSN to a Postgres server this script may create databases on")
    fresh, live = database(dsn, "cv_mig_fresh"), database(dsn, "cv_mig_live")
    stub = (HERE / "auth_stub.sql").read_text()
    try:
        fresh.execute(stub)
        run.apply(fresh, "schema.sql", "functions.sql", "functions_windows.sql", "policies.sql", "engine.sql")
        live.execute(stub)
        for name in ("schema.sql", "functions.sql", "policies.sql", "engine.sql"):
            live.execute(base_file(name))
        pid, ids = legacy_rows(live)
        for _ in range(2):
            for name in NEWER:
                live.execute((DB / "migrations" / name).read_text(encoding="utf-8"))
        run.check("the migrations paste twice on the live branch", True)

        (f_fn, f_col, f_trig), (l_fn, l_col, l_trig) = shape(fresh), shape(live)
        for name in sorted(set(f_fn) | set(l_fn)):
            run.check(f"function matches the files: {name}", f_fn.get(name) == l_fn.get(name),
                      "missing" if name not in l_fn or name not in f_fn else "body or grants differ")
        run.check("columns match the files", f_col == l_col, str(sorted(f_col ^ l_col)))
        run.check("triggers and indexes match the files", f_trig == l_trig, str(sorted(f_trig ^ l_trig)))
        try:
            live.execute("insert into cv2_sims (season, kind, status) values (2031, 'regular', 'scheduled')")
            run.check("a second scheduled sim is refused", False, "inserted")
        except psycopg.errors.UniqueViolation:
            run.check("a second scheduled sim is refused", True)

        rows = dict(live.execute("""select team, (season, status) from cv2_college_offers where player_id = %s
            union all select team, (season, status) from cv2_contract_offers where player_id = %s""", [pid, pid]).fetchall())
        run.check("old college offers get their season and expire", rows["OLD"] == ("2030", "expired"), str(rows))
        run.check("a college offer with no sim keeps its row, with no season", rows["ORF"] == (None, "offered"), str(rows))
        run.check("this season's offers stay open", rows["NOW"] == ("2031", "offered") and rows["K_NOW"] == ("2031", "offered"), str(rows))
        run.check("old contract offers expire, old picks stay as history",
                  rows["K_OLD"] == ("2030", "expired") and rows["K_PICKED"] == ("2030", "picked"), str(rows))
        run.as_user(live, OLD_PLAYER)
        me = run.call(live, "cv2_me")
        run.check("cv2_me shows only this season's offers", [o["team"] for o in me["college_offers"]] == ["NOW"]
                  and [o["team"] for o in me["contract_offers"]] == ["K_NOW"], str(me["college_offers"]) + str(me["contract_offers"]))
        run.expect_error(live, "an old site's week call is told to reload", "out of date",
                         "select public.cv2_set_week(focus => 'shooting', challenge_id => null, sliders => null, for_player => %s)", [pid])
        run.as_admin(live)
        off = live.execute("select id from cv2_sims where status = 'scheduled'").fetchone()[0]
        got = live.execute("select declare_early, declare_sim_id from cv2_players where id = %s", [ids["declared"]]).fetchone()
        run.check("a draft call from before the upgrade counts for the open offseason window", got == (True, off), str(got))
        live.execute("update cv2_sims set status = 'done' where status = 'scheduled'")
        live.execute("update cv2_players set declare_early = true, declare_sim_id = null where id = %s", [pid])
        live.execute((DB / "migrations" / NEWER[-1]).read_text(encoding="utf-8"))
        got = live.execute("select declare_early from cv2_players where id = %s", [pid]).fetchone()[0]
        run.check("a draft flag with no sim and no open window is cleared", got is False, str(got))
        run_windows_tests(live, run)
        run_review4_tests(live, run)
        run_review5_tests(live, run)
        run_review6_tests(live, run)
        run_review7_tests(live, run)
    finally:
        fresh.close()
        live.close()
    print(f"\n{run.RESULTS['ok']} passed, {run.RESULTS['fail']} failed")
    sys.exit(1 if run.RESULTS["fail"] else 0)


if __name__ == "__main__":
    main()
