import os
#!/usr/bin/env python3
import datetime
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "engine"))
sys.path.insert(0, str(HERE.parents[1] / "engine" / "tests"))

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("db_run", HERE / "run.py")
run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run)
BIN, DB, PORT, RESULTS, check, start_cluster = run.BIN, run.DB, run.PORT, run.RESULTS, run.check, run.start_cluster

import gateway_contract  # noqa: E402
from cv.store import HttpRest, RestGateway, SupabaseStore  # noqa: E402
from cv.store import rows as player_rows  # noqa: E402


class Reply:
    def __init__(self, body, status=200):
        self.status_code, self._body = status, body
        self.text = "null" if body is None else json.dumps(body, default=str)

    def json(self):
        return json.loads(self.text)


def plain(value):
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return value


class PgSession:
    """A tiny PostgREST stand-in: the verbs HttpRest and SupabaseStore send, executed against Postgres."""

    def __init__(self, conn):
        self.conn = conn

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        path = url.split("/rest/v1/", 1)[1]
        try:
            return self.dispatch(method, path, dict(params or {}), json, (headers or {}).get("Prefer", ""))
        except psycopg.Error as e:
            return Reply({"message": str(e)}, 400)

    def jsonb_columns(self, table):
        rows = self.conn.execute("select column_name from information_schema.columns where table_schema = 'public' "
                                 "and table_name = %s and data_type = 'jsonb'", [table]).fetchall()
        return {r[0] for r in rows}

    def filters(self, params):
        parts, args = [], []
        for col, spec in params.items():
            if col in ("select", "order", "limit", "on_conflict"):
                continue
            if spec.startswith("eq."):
                parts.append(sql.SQL("{}::text = %s").format(sql.Identifier(col)))
                args.append(spec[3:])
            elif spec.startswith("in.("):
                parts.append(sql.SQL("{}::text = any(%s)").format(sql.Identifier(col)))
                args.append(spec[4:-1].split(","))
            elif spec.startswith("like."):
                parts.append(sql.SQL("{}::text like %s").format(sql.Identifier(col)))
                args.append(spec[5:].replace("*", "%"))
            else:
                raise psycopg.Error("unsupported filter " + spec)
        where = sql.SQL(" where ") + sql.SQL(" and ").join(parts) if parts else sql.SQL("")
        return where, args

    def rows(self, query, args):
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(query, args)
            return [{k: plain(v) for k, v in r.items()} for r in cur.fetchall()] if cur.description else []

    def dispatch(self, method, path, params, body, prefer):
        if path.startswith("rpc/"):
            names = list(body or {})
            call = sql.SQL("select public.{}({}) as r").format(sql.Identifier(path[4:]), sql.SQL(", ").join(
                sql.SQL("{} => %s").format(sql.Identifier(n)) for n in names))
            args = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in body.values()]
            rows = self.rows(call, args)
            return Reply(rows[0]["r"] if rows else None)
        table = sql.Identifier(path)
        where, fargs = self.filters(params)
        if method == "GET":
            cols = params.get("select", "*")
            colsql = sql.SQL("*") if cols == "*" else sql.SQL(", ").join(sql.Identifier(c) for c in cols.split(","))
            query = sql.SQL("select {} from {}").format(colsql, table) + where
            if "order" in params:
                col, _, direction = params["order"].partition(".")
                query += sql.SQL(" order by {} {}").format(sql.Identifier(col), sql.SQL(direction or "asc"))
            if "limit" in params:
                query += sql.SQL(" limit {}").format(sql.Literal(int(params["limit"])))
            return Reply(self.rows(query, fargs))
        if method == "DELETE":
            self.rows(sql.SQL("delete from {}").format(table) + where, fargs)
            return Reply(None)
        if method == "PATCH":
            sets = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in body)
            js = self.jsonb_columns(path)
            args = [Jsonb(v) if k in js else v for k, v in body.items()] + fargs
            return Reply(self.rows(sql.SQL("update {} set {}").format(table, sets) + where + sql.SQL(" returning *"), args))
        rows = body if isinstance(body, list) else [body]
        cols = list(rows[0])
        js = self.jsonb_columns(path)
        query = sql.SQL("insert into {} ({}) values ({})").format(
            table, sql.SQL(", ").join(sql.Identifier(c) for c in cols), sql.SQL(", ").join(sql.Placeholder() for _ in cols))
        if "on_conflict" in params:
            keys = params["on_conflict"].split(",")
            target = sql.SQL(", ").join(sql.Identifier(k) for k in keys)
            rest = [c for c in cols if c not in keys]
            if "ignore-duplicates" in prefer or not rest:
                query += sql.SQL(" on conflict ({}) do nothing").format(target)
            else:
                query += sql.SQL(" on conflict ({}) do update set {}").format(target, sql.SQL(", ").join(
                    sql.SQL("{} = excluded.{}").format(sql.Identifier(c), sql.Identifier(c)) for c in rest))
        query += sql.SQL(" returning *")
        out = []
        for r in rows:
            out += self.rows(query, [Jsonb(r[c]) if c in js else r[c] for c in cols])
        return Reply(out if "representation" in prefer else None)


def main():
    dsn = os.environ.get("CV_TEST_DSN")
    if dsn:
        data, sh, target = run.fresh_database(dsn)
    else:
        data, sh = start_cluster()
        target = f"host={data} port={PORT} user=postgres dbname=postgres"
    try:
        conn = psycopg.connect(target, autocommit=True)
        tree = DB.parent / "game" / "tree.json"
        subprocess.run([sys.executable, str(DB / "seed_tree.py"), str(tree), str(data / "seed.sql")], check=True)
        conn.execute((HERE / "auth_stub.sql").read_text())
        for _ in range(2):
            run.apply(conn, "schema.sql", "functions.sql", "functions_windows.sql", "policies.sql")
            conn.execute((data / "seed.sql").read_text())
            run.apply(conn, "engine.sql")
        check("engine.sql applies twice on top of the base files", True)
        run_tests(conn)
        conn.close()
    finally:
        if not dsn:
            sh(f"{BIN}/pg_ctl -D {data}/d -m immediate stop")
        shutil.rmtree(data, ignore_errors=True)
    print(f"\n{RESULTS['ok']} passed, {RESULTS['fail']} failed")
    sys.exit(1 if RESULTS["fail"] else 0)


def make_player(conn, tag, points=5):
    uid = str(uuid.uuid4())
    conn.execute("insert into auth.users (id, email, raw_user_meta_data) values (%s, %s, %s)",
                 [uid, tag + "@x.com", Jsonb({"user_name": tag})])
    row = conn.execute(
        "insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight, status, points,"
        " slider_ranges, ratings) values (%s, %s, 'Test', 7, 'SG', 76, 190, 'active', %s, %s, %s) returning id",
        [uid, tag.title(), points, Jsonb({k: {"lo": -1, "hi": 1} for k in ("threes", "physical", "gamble_defense")}), Jsonb({"JumpShot": 50})]).fetchone()
    return str(row[0])


def run_tests(conn):
    session = PgSession(conn)
    store = SupabaseStore(url="http://pg", key="svc", session=session)
    store.put("state", "uni", {"a": 1})
    store.put("state", "uni", {"a": 2})
    check("engine state kv upserts", store.get("state", "uni") == {"a": 2})
    check("journal insert_new is once only", store.insert_new("journal", "k:1", {"x": 1}) and not store.insert_new("journal", "k:1", {"x": 2}))
    check("journal prefix list", [r["key"] for r in store.list("journal", "k:")] == ["k:1"])
    store.delete("journal", "k:1")
    check("kv delete", store.get("journal", "k:1") is None)

    a, b = make_player(conn, "alpha"), make_player(conn, "bravo")
    gw = RestGateway(HttpRest(url="http://pg", key="svc", session=session))
    tables = ["cv2_point_ledger", "cv2_challenge_offers", "cv2_challenge_results", "cv2_choice_card_deals",
              "cv2_college_offers", "cv2_news", "cv2_draft_picks", "cv2_draft_board"]

    def count(table):
        assert table in tables
        return conn.execute(f"select count(*) from {table}").fetchone()[0]

    gateway_contract.run(gw, check, count, [a, b])
    row = conn.execute("select level, team, ratings->>'JumpShot', points from cv2_players where id = %s", [a]).fetchone()
    check("db row reflects the gateway writes", row == ("college", "Duke", "55", 0), str(row))
    gw.update_players({a: {"ratings_prev": {"JumpShot": 54}, "public_id": "p_" + a.replace("-", "")[:8], "last_focus": "shooting", "declare_early": False}})
    row = conn.execute("select ratings_prev->>'JumpShot', public_id, last_focus, declare_early from cv2_players where id = %s", [a]).fetchone()
    check("engine fills ratings_prev, public_id, last_focus", row == ("54", "p_" + a.replace("-", "")[:8], "shooting", False), str(row))
    conn.execute("update cv2_players set height_target = 82, growth = 'giants', archetype2 = 'post' where id = %s", [b])
    live = {r["id"]: r for r in gw.live_players()}
    friend = player_rows.friend_from_row(live[b])
    check("engine reads dream height, growth and second archetype", (friend["height_start"], friend["height_target"],
          friend["growth"], friend["archetype2"]) == (76, 82, "giants", "post"), str(friend))
    friend.update(height=79, status="active", level="prep")
    gw.update_players({b: player_rows.player_update(friend)})
    row = conn.execute("select height_in, height_target from cv2_players where id = %s", [b]).fetchone()
    check("engine writes the grown height to the player row", row == (79, 82), str(row))
    player_rows.sync_from_row(friend, dict(live[b], height_in=79), None)
    check("a later pull keeps the starting height", friend["height_start"] == 76)
    bal = conn.execute("select balance_after from cv2_point_ledger where player_id = %s order by id", [a]).fetchall()
    check("ledger balances recorded", [r[0] for r in bal] == [17, 0], str(bal))

    pid = a
    check("ledger rpc ignores a repeat", conn.execute("select public.cv2_ledger_once(%s, 3, 'x', 'r:1')", [pid]).fetchone()[0] == 3
          and conn.execute("select public.cv2_ledger_once(%s, 3, 'x', 'r:1')", [pid]).fetchone()[0] is None)
    check("news rpc reports a repeat", conn.execute("select public.cv2_news_once('k9', 'k', 'h')").fetchone()[0] is True
          and conn.execute("select public.cv2_news_once('k9', 'k', 'h')").fetchone()[0] is False)
    try:
        conn.execute("insert into cv2_point_ledger (player_id, delta, reason, ref, balance_after) values (%s, 1, 'x', 'r:1', 1)", [pid])
        check("unique ledger index backs the rpc", False)
    except psycopg.errors.UniqueViolation:
        check("unique ledger index backs the rpc", True)

    nodes = conn.execute("select id, effects from cv2_tree_nodes where effects ? 'slider_range' order by id").fetchall()
    neg = next(n for n in nodes if any(v < 0 for v in n[1]["slider_range"].values()))
    key = next(iter(neg[1]["slider_range"]))
    conn.execute("insert into cv2_player_nodes (player_id, node_id, cost_paid) values (%s, %s, 0)", [b, neg[0]])
    got = conn.execute("select public.cv2_slider_ranges(%s) -> %s", [b, key]).fetchone()[0]
    check("a negative slider node opens the low side only", got == {"lo": -2, "hi": 1}, str(got))
    conn.execute("delete from cv2_player_nodes where player_id = %s", [b])
    got = conn.execute("select public.cv2_slider_ranges(%s) -> %s", [b, key]).fetchone()[0]
    check("no node leaves the base range", got == {"lo": -1, "hi": 1}, str(got))
    check("the old range trigger is gone", conn.execute("select count(*) from pg_trigger where tgname = 'cv2_slider_ranges_from_nodes'").fetchone()[0] == 0)

    for who in ("anon", "authenticated"):
        conn.execute(f"set role {who}")
        try:
            conn.execute("select * from cv2_engine_state")
            check(f"{who} cannot read engine state", False)
        except psycopg.errors.InsufficientPrivilege:
            check(f"{who} cannot read engine state", True)
        conn.execute("reset role")
    conn.execute("set role service_role")
    check("service role reads engine state", conn.execute("select count(*) from cv2_engine_state").fetchone()[0] == 1)
    conn.execute("reset role")
    check("pause settings seeded", conn.execute("select count(*) from cv2_settings where key in ('sims_paused', 'run_now_requested')").fetchone()[0] == 2)
    run_move_gateway(conn, gw, a)
    run_fans_gateway(conn, gw, a)


def run_move_gateway(conn, gw, pid):
    rid = conn.execute("insert into cv2_move_requests (player_id, season, level, kind) values (%s, 2031, 'prep', 'transfer') "
                       "returning id", [pid]).fetchone()[0]
    rows = gw.move_requests(2031)
    check("engine reads this season's requests", [r["id"] for r in rows] == [rid] and rows[0]["status"] == "open", str(rows))
    offer = {"player_id": pid, "request_id": rid, "season": 2031, "team": "ARI", "kind": "transfer", "sim_id": None,
             "details": {"would_be": 4, "now": 11, "friends": ["Bo"], "score": 7.5}}
    gw.put_transfer_offers([offer])
    gw.put_transfer_offers([offer])
    got = conn.execute("select count(*), max(details->>'would_be') from cv2_transfer_offers where request_id = %s", [rid]).fetchone()
    check("transfer offers stored once", got == (1, "4"), str(got))
    gw.update_move_requests({rid: {"status": "offered", "result": {}}})
    conn.execute("update cv2_move_requests set status = 'withdrawn' where id = %s", [rid])
    gw.update_move_requests({rid: {"status": "moved", "result": {"to": "ARI"}}})
    got = conn.execute("select status from cv2_move_requests where id = %s", [rid]).fetchone()[0]
    check("the engine never writes over a withdrawal", got == "withdrawn", got)
    friend = {"ratings": {"JumpShot": 50}, "tendencies": {}, "level": "prep", "team": "ALB", "height": 76, "status": "active",
              "id": "p_x", "move_watch": {"season": 2031, "buried": 2, "need": 3, "last": [4.0, 6.5], "rank": 11, "mpg": 5.2,
                                          "eligible": False, "team": "ALB"}}
    gw.update_players({pid: player_rows.player_update(friend)})
    got = conn.execute("select move_eligible, move_watch->>'buried', move_watch ? 'team' from cv2_players where id = %s", [pid]).fetchone()
    check("the minutes meter lands on the player row", got == (False, "2", False), str(got))


def run_fans_gateway(conn, gw, pid):
    sim = conn.execute("insert into cv2_sims (kind, status, seq) values ('regular', 'done', 7) returning id").fetchone()[0]
    log = {"player_id": pid, "sim_id": sim, "season": 2031, "level": "prep", "total": 120, "split": {"home": 40, "local": 70, "national": 10},
           "sources": {"games": 30}, "moments": ["Dropped 31 on Ridge"]}
    gw.put_fan_log([log])
    gw.put_fan_log([dict(log, total=125)])
    got = conn.execute("select count(*), max(total) from cv2_fan_log where player_id = %s", [pid]).fetchone()
    check("the fan log upserts one row per sim", got == (1, 125), str(got))
    offer = {"key": f"s7:{pid}:gooch", "player_id": pid, "brand_id": "gooch", "name": "Gooch's Pizza Barn", "blurb": "Box.",
             "level": "prep", "tier": 1, "pay": 1, "sims": 6, "sims_left": 6, "exposure": 2, "goal": {"text": "Score 8 in a game"},
             "status": "offered", "offered_sim_id": sim, "expires_seq": 9}
    ids = gw.put_brand_offers([offer])
    again = gw.put_brand_offers([offer])
    did = ids.get(offer["key"])
    check("brand offers insert once and come back with ids", did and again == ids, str((ids, again)))
    check("brand status reads back", gw.brand_status([did]) == {did: "offered"})
    conn.execute("update cv2_brand_deals set status = 'dropped' where id = %s", [did])
    gw.update_brand({did: ("active", {"status": "active", "sims_left": 5, "paid": 1, "goals_hit": 0})})
    got = conn.execute("select status, sims_left from cv2_brand_deals where id = %s", [did]).fetchone()
    check("the engine never writes over a dropped deal", got == ("dropped", 6), str(got))
    gw.update_brand({did: ("dropped", {"status": "dropped", "sims_left": 6, "paid": 2, "goals_hit": 1})})
    check("a matching status update lands", conn.execute("select paid from cv2_brand_deals where id = %s", [did]).fetchone()[0] == 2)
    gw.update_players({pid: {"fan_split": {"home": 40, "local": 70, "national": 10}, "fans": 120}})
    got = conn.execute("select fans, fan_split->>'local' from cv2_players where id = %s", [pid]).fetchone()
    check("fan split lands on the player row", got == (120, "70"), str(got))


if __name__ == "__main__":
    main()
