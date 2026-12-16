"""Transfer, portal and trade request RPCs. Called from run.py with its helpers so the pass count stays shared."""
import psycopg
from psycopg import errors

DAVE = "00000000-0000-0000-0000-0000000000d1"
ERIN = "00000000-0000-0000-0000-0000000000e1"
BOB = "00000000-0000-0000-0000-00000000000b"


def run_moves_tests(conn, t):
    check, expect_error, as_user, as_admin, call_kw = t.check, t.expect_error, t.as_user, t.as_admin, t.call_kw
    as_admin(conn)
    for uid, mail in ((DAVE, "d@x.com"), (ERIN, "e@x.com")):
        conn.execute("insert into auth.users (id, email) values (%s, %s) on conflict do nothing", [uid, mail])
    conn.execute("update cv2_sims set status = 'done' where status = 'scheduled'")
    sim = conn.execute("insert into cv2_sims (season, number, kind, status, scheduled_at) values "
                       "(2026, 5, 'regular', 'scheduled', now() + interval '1 day') returning id").fetchone()[0]
    as_user(conn, DAVE, {"user_name": "dave"})
    first = t.call(conn, "cv2_create_player", t.good_payload(first_name="Dale"))["id"]
    second = t.call(conn, "cv2_create_player", t.good_payload(first_name="Drew", jersey=8))["id"]
    as_admin(conn)
    conn.execute("update cv2_players set status = 'active', level = 'prep', team = 'ALB', fans = 40, mood = 50 "
                 "where profile_id = %s", [DAVE])
    conn.execute("update cv2_settings set value = 'false' where key = 'moves_enabled'")
    as_user(conn, DAVE)
    req = "select public.cv2_request_move(for_player => %s)"
    expect_error(conn, "moves stay shut until the switch is on", "not open yet", req, [first])
    mine = call_kw(conn, "cv2_my_move", for_player=first)
    check("my_move reports the switch and the cost", mine["enabled"] is False and mine["cost"] == {"fans": 30, "mood": 3}
          and mine["request"] is None and mine["offers"] == [], str(mine))
    as_admin(conn)
    conn.execute("update cv2_settings set value = 'true' where key = 'moves_enabled'")
    as_user(conn, DAVE)
    expect_error(conn, "a guy in the rotation cannot ask", "outside the top 8", req, [first])
    as_admin(conn)
    conn.execute("update cv2_players set move_eligible = true where id = %s", [first])
    as_user(conn, DAVE)
    expect_error(conn, "two players means say which one", "Pick which player", "select public.cv2_request_move()")
    as_user(conn, BOB)
    expect_error(conn, "someone else's player cannot ask", "not yours", req, [first])
    as_user(conn, DAVE)
    got = call_kw(conn, "cv2_request_move", for_player=first)
    row = conn.execute("select fans, mood, move_eligible from cv2_players where id = %s", [first]).fetchone()
    check("asking costs 30 fans and 3 mood", row == (10, 47, False) and got["cost"] == {"fans": 30, "mood": 3}, str((row, got)))
    check("the request lands for this season as a prep transfer", got["season"] == 2026 and got["kind"] == "transfer"
          and got["status"] == "open" and got["filed_sim_id"] == sim, str(got))
    other = conn.execute("select fans, mood from cv2_players where id = %s", [second]).fetchone()
    check("for_player only charges the chosen player", other == (40, 50), str(other))
    as_admin(conn)
    conn.execute("update cv2_players set move_eligible = true where id = %s", [first])
    as_user(conn, DAVE)
    expect_error(conn, "one ask per season", "already asked", req, [first])
    check("my_move shows the open request", call_kw(conn, "cv2_my_move", for_player=first)["request"]["status"] == "open")
    out = call_kw(conn, "cv2_withdraw_move", for_player=first)
    row = conn.execute("select status from cv2_move_requests where player_id = %s", [first]).fetchone()
    fans = conn.execute("select fans, mood from cv2_players where id = %s", [first]).fetchone()
    check("withdraw closes it and refunds nothing", out["refund"] == 0 and row == ("withdrawn",) and fans == (10, 47), str((out, row, fans)))
    expect_error(conn, "nothing left to withdraw", "no open request", "select public.cv2_withdraw_move(for_player => %s)", [first])
    expect_error(conn, "a withdrawn ask still uses up the season", "already asked", req, [first])

    as_admin(conn)
    conn.execute("update cv2_players set move_eligible = true, fans = 12 where id = %s", [second])
    as_user(conn, DAVE)
    got = call_kw(conn, "cv2_request_move", for_player=second)
    check("fans never go below zero", got["cost"]["fans"] == 12
          and conn.execute("select fans from cv2_players where id = %s", [second]).fetchone()[0] == 0, str(got))
    as_admin(conn)
    rid = got["id"]
    offers = [conn.execute("insert into cv2_transfer_offers (player_id, request_id, season, team, kind, details) values "
                           "(%s, %s, 2026, %s, 'transfer', %s) returning id",
                           [second, rid, team, psycopg.types.json.Jsonb({"would_be": n + 3, "score": 9 - n, "friends": []})]).fetchone()[0]
              for n, team in enumerate(("ARI", "BUF", "CHI"))]
    as_user(conn, DAVE)
    expect_error(conn, "no pick before the engine opens the offers", "no longer open",
                 "select public.cv2_pick_transfer(%s, %s)", [offers[0], second])
    as_admin(conn)
    conn.execute("update cv2_move_requests set status = 'offered' where id = %s", [rid])
    as_user(conn, DAVE)
    call_kw(conn, "cv2_pick_transfer", offer_id=offers[1], for_player=second)
    call_kw(conn, "cv2_pick_transfer", offer_id=offers[0], for_player=second)
    picked = conn.execute("select team from cv2_transfer_offers where request_id = %s and status = 'picked'", [rid]).fetchall()
    check("a pick can change until the offseason", picked == [("ARI",)] and
          conn.execute("select pick from cv2_move_requests where id = %s", [rid]).fetchone()[0] == "ARI", str(picked))
    mine = call_kw(conn, "cv2_my_move", for_player=second)
    check("my_move lists the offers best first with projected depth", [o["team"] for o in mine["offers"]] == ["ARI", "BUF", "CHI"]
          and mine["offers"][0]["details"]["would_be"] == 3, str(mine["offers"]))
    expect_error(conn, "an offer for the other player is refused", "not yours",
                 "select public.cv2_pick_transfer(%s, %s)", [offers[0], first])
    expect_error(conn, "only pro players rank teams", "no trade request", "select public.cv2_rank_trade(%s, %s)", [[offers[0]], second])

    as_user(conn, ERIN, {"user_name": "erin"})
    pro = t.call(conn, "cv2_create_player", t.good_payload(first_name="Eli"))["id"]
    as_admin(conn)
    conn.execute("update cv2_players set status = 'active', level = 'pro', team = 'DEN', move_eligible = true, fans = 100 where id = %s", [pro])
    as_user(conn, ERIN)
    got = call_kw(conn, "cv2_request_move", prefs=["LAL"], for_player=pro)
    check("a pro asks for a trade", got["kind"] == "trade" and got["prefs"] == ["LAL"], str(got))
    as_admin(conn)
    teams = ("LAL", "MIA", "NYK")
    ids = [conn.execute("insert into cv2_transfer_offers (player_id, request_id, season, team, kind) values "
                        "(%s, %s, 2026, %s, 'trade') returning id", [pro, got["id"], team]).fetchone()[0] for team in teams]
    conn.execute("update cv2_move_requests set status = 'offered' where id = %s", [got["id"]])
    as_user(conn, ERIN)
    out = conn.execute("select public.cv2_rank_trade(%s, %s)", [[ids[2], ids[0]], pro]).fetchone()[0]
    ranks = dict(conn.execute("select team, rank from cv2_transfer_offers where request_id = %s", [got["id"]]).fetchall())
    check("a pro ranks his teams", out["prefs"] == ["NYK", "LAL"] and ranks == {"NYK": 1, "LAL": 2, "MIA": None}, str((out, ranks)))
    expect_error(conn, "pro offers are ranked, not picked", "Rank them instead", "select public.cv2_pick_transfer(%s, %s)", [ids[0], pro])
    expect_error(conn, "at most 3 different teams", "different teams", "select public.cv2_rank_trade(%s, %s)", [[ids[0], ids[0]], pro])
    as_user(conn, DAVE)
    expect_error(conn, "nobody else ranks his teams", "not yours", "select public.cv2_rank_trade(%s, %s)", [[ids[0]], pro])

    as_admin(conn)
    conn.execute("delete from cv2_move_requests where player_id = %s", [first])
    conn.execute("update cv2_players set move_eligible = true where id = %s", [first])
    conn.execute("update cv2_sims set kind = 'offseason' where id = %s", [sim])
    as_user(conn, DAVE)
    expect_error(conn, "no new asks once the season is over", "during the season", req, [first])
    as_admin(conn)
    conn.execute("update cv2_sims set kind = 'playoff', scheduled_at = now() - interval '1 minute' where id = %s", [sim])
    as_user(conn, DAVE)
    expect_error(conn, "no asks while the sim runs", "about to run", req, [first])
    as_admin(conn)
    conn.execute("update cv2_sims set scheduled_at = now() + interval '1 day' where id = %s", [sim])
    conn.execute("update cv2_players set level = 'college', declare_early = true, declare_sim_id = %s where id = %s", [sim, first])
    as_user(conn, DAVE)
    expect_error(conn, "early declarers cannot enter the portal", "declared for the draft", req, [first])
    as_admin(conn)
    conn.execute("update cv2_players set declare_early = false where id = %s", [first])
    conn.execute("insert into cv2_move_requests (player_id, season, level, kind, status) values (%s, 2025, 'college', 'portal', 'moved')", [first])
    as_user(conn, DAVE)
    expect_error(conn, "one completed move per level", "moved once", req, [first])
    as_admin(conn)
    conn.execute("update cv2_players set level = 'pro' where id = %s", [first])
    as_user(conn, DAVE)
    check("pros can ask again after an earlier move", call_kw(conn, "cv2_request_move", for_player=first)["kind"] == "trade")

    as_user(conn, DAVE)
    seen = {r[0] for r in conn.execute("select player_id::text from cv2_move_requests").fetchall()}
    check("a friend only sees his own requests", seen == {first, second}, str(seen))
    as_admin(conn)
    conn.execute("set role anon")
    try:
        conn.execute("select * from cv2_move_requests")
        check("anon cannot read requests", False)
    except errors.InsufficientPrivilege:
        check("anon cannot read requests", True)
    conn.execute("reset role")
    conn.execute("set role anon")
    row = conn.execute("select move_eligible, move_watch from cv2_players where id = %s", [pro]).fetchone()
    check("the minutes meter is public like the rest of the card", row == (False, {}), str(row))
    conn.execute("reset role")
    conn.execute("update cv2_settings set value = 'false' where key = 'moves_enabled'")
    conn.execute("update cv2_sims set status = 'done' where id = %s", [sim])
