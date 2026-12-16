"""Decision windows against the runner's claim (review 3 findings 2, 6 and 9). Called from run.py with its helpers.
A second and third connection play the runner, so the claim really races the friend's save."""
import threading
import time

import psycopg
from psycopg import errors
from psycopg.types.json import Jsonb

USERS = {n: f"00000000-0000-0000-0000-0000000009{i:02d}" for i, n in enumerate(("wes", "cora", "pam", "tia", "mo"))}


def connect(conn):
    extra = {"password": conn.info.password} if conn.info.password else {}
    return psycopg.connect(conn.info.dsn, autocommit=True, **extra)


def run_windows_tests(conn, t):
    check, expect_error, as_user, as_admin, call_kw = t.check, t.expect_error, t.as_user, t.as_admin, t.call_kw
    runner, friend = connect(conn), connect(conn)
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
    for name, uid in USERS.items():
        conn.execute("insert into auth.users (id, email) values (%s, %s) on conflict do nothing", [uid, name + "@x.com"])

    def player(name, level):
        return str(conn.execute("""insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight,
            status, level, team, move_eligible, slider_ranges) values (%s, %s, 'W', 5, 'PG', 74, 180, 'active', %s, 'ALB', true, %s)
            returning id""", [USERS[name], name.title(), level, Jsonb({"threes": {"lo": -1, "hi": 1}})]).fetchone()[0])

    def sim(season, kind, status, seq, at="now() + interval '1 day'"):
        return conn.execute(f"insert into cv2_sims (season, kind, status, seq, scheduled_at) values (%s, %s, %s, %s, {at}) returning id",
                            [season, kind, status, seq]).fetchone()[0]

    def set_sim(sid, sql):
        as_admin(conn)
        conn.execute(f"update cv2_sims set {sql} where id = %s", [sid])

    wes, cora, pam, tia = player("wes", "prep"), player("cora", "college"), player("pam", "pro"), player("tia", "prep")
    conn.execute("update cv2_players set class_year = 2 where id = %s", [cora])
    done = sim(2040, "regular", "done", 40, "null")
    nxt = sim(2040, "regular", "scheduled", 41)

    # finding 2: the page names the sim it shows; an old tab cannot save into the next sim
    as_user(conn, USERS["wes"])
    week = "select public.cv2_set_week(focus => 'shooting', for_player => %s, expected_sim => %s)"
    expect_error(conn, "a week for a sim that already ran is refused", "already ran", week, [wes, done])
    got = call_kw(conn, "cv2_set_week", focus="shooting", for_player=wes, expected_sim=nxt)
    check("a week for the sim on the page saves", got["sim_id"] == nxt, str(got))
    expect_error(conn, "an old page without a sim id is told to reload", "out of date",
                 "select public.cv2_set_week(focus => 'defense', for_player => %s)", [wes])

    # finding 2: a save in flight holds the claim back; a save that waited for a claim is refused
    as_user(friend, USERS["wes"])
    friend.execute("begin")
    friend.execute(week, [wes, nxt])
    runner.execute("set lock_timeout = '300ms'")
    try:
        runner.execute("update cv2_sims set status = 'running' where id = %s", [nxt])
        check("the claim waits for a save in flight", False, "claimed under an open save")
        runner.execute("update cv2_sims set status = 'scheduled' where id = %s", [nxt])
    except errors.LockNotAvailable:
        check("the claim waits for a save in flight", True)
    friend.execute("commit")
    runner.execute("begin")
    runner.execute("update cv2_sims set status = 'running' where id = %s", [nxt])
    out = {}

    def late_save():
        try:
            friend.execute(week, [wes, nxt])
            out["got"] = "saved"
        except psycopg.Error as e:
            out["got"] = str(e)
    th = threading.Thread(target=late_save)
    th.start()
    time.sleep(0.4)
    runner.execute("commit")
    th.join(5)
    check("a save that waited for the claim is refused", "running" in out.get("got", ""), out.get("got"))
    runner.execute("reset lock_timeout")
    friend.execute("reset role")
    set_sim(nxt, "status = 'scheduled'")

    # finding 9: the deadline is the wall clock after the locks, not the start of the transaction
    def late(name, uid, sql, params, needle, sid):
        set_sim(sid, "scheduled_at = clock_timestamp() + interval '0.5 seconds'")
        as_user(conn, uid)
        conn.execute("begin")
        conn.execute("select pg_sleep(0.8)")
        try:
            conn.execute(sql, params)
            check(name, False, "accepted after the cutoff")
        except errors.RaiseException as e:
            check(name, needle in str(e), str(e))
        conn.execute("rollback")
        set_sim(sid, "scheduled_at = now() + interval '1 day'")

    late("a week saved after the cutoff is refused", USERS["wes"], week, [wes, nxt], "about to run", nxt)
    deal = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, options, deadline_seq)
        values (%s, 'w1', '[{"id":"a"}]', 41) returning id""", [wes]).fetchone()[0]
    late("a card answered after the cutoff is refused", USERS["wes"], "select public.cv2_answer_card(%s, 'a')", [deal], "about to run", nxt)
    conn.execute("update cv2_settings set value = 'true' where key = 'moves_enabled'")
    late("a move asked after the cutoff is refused", USERS["tia"], "select public.cv2_request_move(for_player => %s)", [tia],
         "about to run", nxt)

    # brand deals: a drop changes fans, which the engine also writes after the claim
    as_admin(conn)
    brand = conn.execute("""insert into cv2_brand_deals (key, player_id, brand_id, name, level, pay, sims, sims_left, status)
        values ('w:drop', %s, 'zap', 'Zap', 'prep', 1, 4, 4, 'active') returning id""", [wes]).fetchone()[0]
    late("a deal dropped after the cutoff is refused", USERS["wes"], "select public.cv2_drop_deal(%s, %s)", [brand, wes],
         "about to run", nxt)
    as_user(friend, USERS["wes"])
    friend.execute("begin")
    friend.execute("select public.cv2_drop_deal(%s, %s)", [brand, wes])
    runner.execute("set lock_timeout = '300ms'")
    try:
        runner.execute("update cv2_sims set status = 'running' where id = %s", [nxt])
        check("the claim waits for a deal drop in flight", False, "claimed under an open drop")
        runner.execute("update cv2_sims set status = 'scheduled' where id = %s", [nxt])
    except errors.LockNotAvailable:
        check("the claim waits for a deal drop in flight", True)
    friend.execute("rollback")
    runner.execute("reset lock_timeout")
    friend.execute("reset role")

    # finding 6: transfer picks hold the claim back too, and stay in their season
    as_admin(conn)
    old_req = conn.execute("""insert into cv2_move_requests (player_id, season, level, kind, status)
        values (%s, 2039, 'prep', 'transfer', 'offered') returning id""", [tia]).fetchone()[0]
    old_offer = conn.execute("""insert into cv2_transfer_offers (player_id, request_id, season, team, kind)
        values (%s, %s, 2039, 'BUF', 'transfer') returning id""", [tia, old_req]).fetchone()[0]
    req = conn.execute("""insert into cv2_move_requests (player_id, season, level, kind, status)
        values (%s, 2040, 'prep', 'transfer', 'offered') returning id""", [wes]).fetchone()[0]
    offer = conn.execute("""insert into cv2_transfer_offers (player_id, request_id, season, team, kind)
        values (%s, %s, 2040, 'ARI', 'transfer') returning id""", [wes, req]).fetchone()[0]
    as_user(conn, USERS["tia"])
    expect_error(conn, "a transfer offer from last season is refused", "no longer open",
                 "select public.cv2_pick_transfer(%s, %s)", [old_offer, tia])
    as_user(friend, USERS["wes"])
    friend.execute("begin")
    friend.execute("select public.cv2_pick_transfer(%s, %s)", [offer, wes])
    runner.execute("set lock_timeout = '300ms'")
    try:
        runner.execute("update cv2_sims set status = 'running' where id = %s", [nxt])
        check("the claim waits for a transfer pick in flight", False, "claimed under an open pick")
        runner.execute("update cv2_sims set status = 'scheduled' where id = %s", [nxt])
    except errors.LockNotAvailable:
        check("the claim waits for a transfer pick in flight", True)
    friend.execute("commit")
    runner.execute("reset lock_timeout")
    friend.execute("reset role")

    # finding 6: the early draft call closes while the playoff writes land and at the offseason clock
    set_sim(nxt, "kind = 'playoff', status = 'running'")
    off = sim(2040, "offseason", "scheduled", 42)
    as_user(conn, USERS["cora"])
    expect_error(conn, "no draft call while the playoff sim still writes", "running",
                 "select public.cv2_declare_early(true, %s)", [cora])
    set_sim(nxt, "status = 'done'")
    as_user(conn, USERS["cora"])
    got = call_kw(conn, "cv2_declare_early", declare_flag=True, for_player=cora)
    as_admin(conn)
    row = conn.execute("select declare_early, declare_sim_id from cv2_players where id = %s", [cora]).fetchone()
    check("a draft call is tied to the offseason sim", got["declare_early"] is True and row == (True, off), str((got, row)))
    late("a draft call after the cutoff is refused", USERS["cora"], "select public.cv2_declare_early(false, %s)", [cora],
         "about to run", off)

    # finding 6: offers belong to a season; old ones and orphans are hidden and refused
    as_admin(conn)
    mine = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, 'STA', %s) returning season",
                        [tia, done]).fetchone()[0]
    check("a college offer takes the season of the sim that made it", mine == 2040, str(mine))
    orphan = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, 'ORF', null) returning id",
                          [wes]).fetchone()[0]
    good = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, 'GUD', %s) returning id",
                        [wes, done]).fetchone()[0]
    k_old = conn.execute("""insert into cv2_contract_offers (player_id, season, team, salary, years, status)
        values (%s, 2039, 'OLD', 1000000, 2, 'picked') returning id""", [pam]).fetchone()[0]
    k_new = conn.execute("""insert into cv2_contract_offers (player_id, season, team, salary, years)
        values (%s, 2040, 'NEW', 2000000, 2) returning id""", [pam]).fetchone()[0]
    conn.execute("update cv2_contract_offers set season = 1999 where id = %s", [k_new])
    check("an offer's season cannot change", conn.execute("select season from cv2_contract_offers where id = %s",
                                                          [k_new]).fetchone()[0] == 2040)
    as_user(conn, USERS["pam"])
    me = call_kw(conn, "cv2_me", for_player=pam)
    check("cv2_me shows only this season's contract offers", [o["team"] for o in me["contract_offers"]] == ["NEW"],
          str([(o["season"], o["team"], o["status"]) for o in me["contract_offers"]]))
    check("cv2_me says what time the server has", me.get("now") is not None)
    expect_error(conn, "a contract from an earlier season is refused", "no longer open",
                 "select public.cv2_pick_contract(%s, %s)", [k_old, pam])
    as_user(conn, USERS["wes"])
    me = call_kw(conn, "cv2_me", for_player=wes)
    check("cv2_me hides a college offer with no sim", [o["team"] for o in me["college_offers"]] == ["GUD"],
          str([o["team"] for o in me["college_offers"]]))
    expect_error(conn, "a college offer with no sim is refused", "no longer open",
                 "select public.cv2_pick_college(%s, %s)", [orphan, wes])
    late("a college pick after the cutoff is refused", USERS["wes"], "select public.cv2_pick_college(%s, %s)", [good, wes],
         "about to run", off)
    late("a contract pick after the cutoff is refused", USERS["pam"], "select public.cv2_pick_contract(%s, %s)", [k_new, pam],
         "about to run", off)
    set_sim(off, "status = 'done'")
    as_user(conn, USERS["pam"])
    expect_error(conn, "no contract pick when no sim is scheduled", "no longer open",
                 "select public.cv2_pick_contract(%s, %s)", [k_new, pam])
    as_admin(conn)
    k_next = conn.execute("""insert into cv2_contract_offers (player_id, season, team, salary, years)
        values (%s, 2041, 'NXT', 2000000, 2) returning id""", [pam]).fetchone()[0]
    as_user(conn, USERS["pam"])
    expect_error(conn, "no pick for next season before its first sim is scheduled", "No sim is scheduled",
                 "select public.cv2_pick_contract(%s, %s)", [k_next, pam])
    me = call_kw(conn, "cv2_me", for_player=pam)
    check("after the offseason only next season's offers show", [o["team"] for o in me["contract_offers"]] == ["NXT"],
          str([o["team"] for o in me["contract_offers"]]))
    as_user(conn, USERS["wes"])
    expect_error(conn, "no week save when no sim is scheduled", "No sim is scheduled", week, [wes, None])

    as_admin(conn)
    conn.execute("update cv2_settings set value = 'false' where key = 'moves_enabled'")
    runner.close()
    friend.close()


R4 = {n: f"00000000-0000-0000-0000-0000000009{i:02d}" for i, n in enumerate(("fred", "sally", "jun", "rex", "kai"), 10)}


def run_review4_tests(conn, t):
    """Review 4: draft call eligibility and its sim (4), sim_running (6), the clock after the last lock (9), respec (12)."""
    check, expect_error, as_user, as_admin, call_kw = t.check, t.expect_error, t.as_user, t.as_admin, t.call_kw
    runner, friend = connect(conn), connect(conn)
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
    for name, uid in R4.items():
        conn.execute("insert into auth.users (id, email) values (%s, %s) on conflict do nothing", [uid, name + "@x.com"])

    def player(name, level, year=None):
        return str(conn.execute("""insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight,
            status, level, team, move_eligible, class_year, sliders, slider_ranges) values (%s, %s, 'R', 5, 'PG', 74, 180, 'active',
            %s, 'ALB', true, %s, '{"threes": 0}', '{"threes": {"lo": -1, "hi": 1}}') returning id""",
            [R4[name], name.title(), level, year]).fetchone()[0])

    def sim(season, kind, status, seq):
        return conn.execute("""insert into cv2_sims (season, kind, status, seq, scheduled_at)
            values (%s, %s, %s, %s, now() + interval '1 day') returning id""", [season, kind, status, seq]).fetchone()[0]

    def set_sim(sid, sql):
        as_admin(conn)
        conn.execute(f"update cv2_sims set {sql} where id = %s", [sid])

    def row(pid):
        as_admin(conn)
        return conn.execute("select declare_early, declare_sim_id from cv2_players where id = %s", [pid]).fetchone()

    fred, sally, jun = player("fred", "college", 1), player("sally", "college", 2), player("jun", "college")
    rex, kai = player("rex", "prep", 1), player("kai", "pro", 3)
    prev = sim(2050, "playoff", "done", 60)
    off = sim(2050, "offseason", "scheduled", 61)

    # finding 4: only a second-year college player can call the draft, and the page is told so
    declare = "select public.cv2_declare_early(%s, %s)"
    as_user(conn, R4["fred"])
    expect_error(conn, "a freshman cannot enter the draft early", "second college year", declare, [True, fred])
    check("cv2_me tells a freshman he cannot declare", call_kw(conn, "cv2_me", for_player=fred).get("can_declare") is False)
    as_user(conn, R4["jun"])
    check("cv2_me lets a player of unknown year declare", call_kw(conn, "cv2_me", for_player=jun).get("can_declare") is True)
    try:
        call_kw(conn, "cv2_declare_early", declare_flag=True, for_player=jun)
        check("a draft call goes through before the engine writes the year (the engine's draft rule decides)", True)
    except psycopg.Error as e:
        check("a draft call goes through before the engine writes the year (the engine's draft rule decides)", False, str(e))
    as_user(conn, R4["sally"])
    check("cv2_me tells a second-year she can declare", call_kw(conn, "cv2_me", for_player=sally).get("can_declare") is True)
    call_kw(conn, "cv2_declare_early", declare_flag=True, for_player=sally)
    check("a second-year's draft call is tied to the offseason sim", row(sally) == (True, off), str(row(sally)))
    conn.execute("update cv2_players set declare_early = false where id = %s", [sally])
    check("the runner cannot clear a draft call for a sim still to come", row(sally) == (True, off), str(row(sally)))
    as_user(conn, R4["sally"])
    call_kw(conn, "cv2_declare_early", declare_flag=False, for_player=sally)
    check("taking the draft call back clears its sim", row(sally) == (False, None), str(row(sally)))
    as_user(conn, R4["sally"])
    call_kw(conn, "cv2_declare_early", declare_flag=True, for_player=sally)
    set_sim(off, "status = 'running'")
    conn.execute("update cv2_players set declare_early = false where id = %s", [sally])
    check("the runner clears a draft call once its sim is claimed", row(sally) == (False, off), str(row(sally)))

    # finding 6: while a run publishes, a running and a scheduled sim exist together; cv2_me says so
    reg = sim(2051, "preseason", "scheduled", 62)
    as_user(conn, R4["rex"])
    me = call_kw(conn, "cv2_me", for_player=rex)
    check("cv2_me says a sim is running while the next one waits", me.get("sim_running") is True and me["next_sim"]["id"] == reg,
          str(me.get("sim_running")))
    as_admin(conn)
    conn.execute("update cv2_players set public_id = 'p_rex00001' where id = %s", [rex])
    as_user(conn, R4["rex"])
    page = conn.execute("select public.cv2_fans_page('p_rex00001')").fetchone()[0]
    check("the sponsors page gets the same sim state as cv2_me", (page.get("next_sim") or {}).get("id") == reg
          and page.get("sim_running") is True and page.get("now") is not None, str({k: page.get(k) for k in ("sim_running", "now")}))
    set_sim(off, "status = 'done'")
    set_sim(reg, "kind = 'regular'")
    as_user(conn, R4["rex"])
    check("cv2_me says no sim is running", call_kw(conn, "cv2_me", for_player=rex).get("sim_running") is False)

    # finding 4: a flag left from an earlier offseason is not a draft call and does not close the portal
    as_admin(conn)
    conn.execute("update cv2_players set declare_early = true, declare_sim_id = %s where id = %s", [prev, fred])
    as_user(conn, R4["fred"])
    check("cv2_me does not show an old draft call", call_kw(conn, "cv2_me", for_player=fred)["player"]["declare_early"] is False)
    as_admin(conn)
    conn.execute("update cv2_settings set value = 'true' where key = 'moves_enabled'")
    as_user(conn, R4["fred"])
    try:
        got = call_kw(conn, "cv2_request_move", for_player=fred)
    except psycopg.Error as e:
        got = {"error": str(e)}
    check("an old draft flag does not block a portal ask", got.get("status") == "open", str(got))

    # finding 9: a choice that waits on its own row past the cutoff is refused, not just one that waits on the sim
    as_admin(conn)
    conn.execute("update cv2_settings set value = 'true' where key = 'fans_v2_enabled'")
    card = conn.execute("""insert into cv2_choice_card_deals (player_id, card_id, options, deadline_seq)
        values (%s, 'r4', '[{"id":"a"}]', 70) returning id""", [rex]).fetchone()[0]
    college = conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, 'STA', %s) returning id",
                           [rex, reg]).fetchone()[0]
    contract = conn.execute("""insert into cv2_contract_offers (player_id, season, team, salary, years)
        values (%s, 2051, 'NEW', 2000000, 2) returning id""", [kai]).fetchone()[0]
    move = conn.execute("""insert into cv2_move_requests (player_id, season, level, kind, status)
        values (%s, 2051, 'prep', 'transfer', 'offered') returning id""", [rex]).fetchone()[0]
    transfer = conn.execute("""insert into cv2_transfer_offers (player_id, request_id, season, team, kind)
        values (%s, %s, 2051, 'ARI', 'transfer') returning id""", [rex, move]).fetchone()[0]
    trade = conn.execute("""insert into cv2_move_requests (player_id, season, level, kind, status)
        values (%s, 2051, 'pro', 'trade', 'offered') returning id""", [kai]).fetchone()[0]
    traded = conn.execute("""insert into cv2_transfer_offers (player_id, request_id, season, team, kind)
        values (%s, %s, 2051, 'BOS', 'trade') returning id""", [kai, trade]).fetchone()[0]
    offered = conn.execute("""insert into cv2_brand_deals (key, player_id, brand_id, name, level, pay, sims, sims_left, status)
        values ('r4:pick', %s, 'zap', 'Zap', 'prep', 1, 4, 4, 'offered') returning id""", [rex]).fetchone()[0]
    active = conn.execute("""insert into cv2_brand_deals (key, player_id, brand_id, name, level, pay, sims, sims_left, status)
        values ('r4:drop', %s, 'zip', 'Zip', 'pro', 1, 4, 4, 'active') returning id""", [kai]).fetchone()[0]

    def held(name, who, sql, params, table, rid):
        set_sim(reg, "scheduled_at = clock_timestamp() + interval '0.6 seconds'")
        runner.execute("begin")
        runner.execute(f"select 1 from {table} where id = %s for update", [rid])
        out = {}

        def go():
            try:
                friend.execute(sql, params)
                out["got"] = "accepted"
            except psycopg.Error as e:
                out["got"] = str(e)
        as_user(friend, R4[who])
        th = threading.Thread(target=go)
        th.start()
        time.sleep(1.0)
        runner.execute("commit")
        th.join(5)
        friend.execute("reset role")
        check(name, "about to run" in out.get("got", ""), out.get("got"))
        set_sim(reg, "scheduled_at = now() + interval '1 day'")

    held("a card that waited on its row past the cutoff is refused", "rex", "select public.cv2_answer_card(%s, 'a')", [card],
         "cv2_choice_card_deals", card)
    held("a college pick that waited past the cutoff is refused", "rex", "select public.cv2_pick_college(%s, %s)", [college, rex],
         "cv2_college_offers", college)
    held("a contract pick that waited past the cutoff is refused", "kai", "select public.cv2_pick_contract(%s, %s)", [contract, kai],
         "cv2_contract_offers", contract)
    held("a transfer pick that waited past the cutoff is refused", "rex", "select public.cv2_pick_transfer(%s, %s)", [transfer, rex],
         "cv2_move_requests", move)
    held("a withdraw that waited past the cutoff is refused", "rex", "select public.cv2_withdraw_move(%s)", [rex],
         "cv2_move_requests", move)
    held("a trade rank that waited past the cutoff is refused", "kai", "select public.cv2_rank_trade(%s, %s)", [[traded], kai],
         "cv2_move_requests", trade)
    held("a deal pick that waited past the cutoff is refused", "rex", "select public.cv2_pick_deal(%s, %s)", [offered, rex],
         "cv2_brand_deals", offered)
    held("a deal drop that waited past the cutoff is refused", "kai", "select public.cv2_drop_deal(%s, %s)", [active, kai],
         "cv2_brand_deals", active)

    # finding 12: respec keeps the week's own sliders (clamped to the new ranges) and waits its turn like any choice
    as_admin(conn)
    cost = conn.execute("select value from cv2_settings where key = 'respec_cost'").fetchone()[0]
    conn.execute("update cv2_settings set value = %s where key = 'respec_cost'", [Jsonb({**cost, "prep": 0, "pro": 0})])
    conn.execute("update cv2_players set respec_until = now() + interval '1 day', sliders = '{\"threes\": 0}' where id = %s", [rex])
    conn.execute("""insert into cv2_player_week (player_id, sim_id, sliders) values (%s, %s, '{"threes": 1, "physical": 3}')
        on conflict (player_id, sim_id) do update set sliders = excluded.sliders""", [rex, reg])
    set_sim(reg, "scheduled_at = clock_timestamp() - interval '1 second'")
    as_user(conn, R4["rex"])
    expect_error(conn, "no respec once the sim is due", "about to run", "select public.cv2_respec(%s)", [rex])
    set_sim(reg, "scheduled_at = now() + interval '1 day'")
    conn.execute("update cv2_players set respec_until = now() + interval '1 day' where id = %s", [rex])
    as_user(conn, R4["rex"])
    call_kw(conn, "cv2_respec", for_player=rex)
    as_admin(conn)
    week = conn.execute("select sliders from cv2_player_week where player_id = %s and sim_id = %s", [rex, reg]).fetchone()[0]
    check("respec keeps the saved week's sliders, clamped to the new ranges", week == {"threes": 1, "physical": 1}, str(week))
    set_sim(reg, "status = 'done'")
    conn.execute("update cv2_players set respec_until = now() + interval '1 day' where id = %s", [kai])
    as_user(conn, R4["kai"])
    got = call_kw(conn, "cv2_respec", for_player=kai)
    check("respec still works when no week is open", "cost" in got, str(got))

    as_admin(conn)
    conn.execute("update cv2_settings set value = 'false' where key in ('moves_enabled', 'fans_v2_enabled')")
    conn.execute("update cv2_settings set value = %s where key = 'respec_cost'", [Jsonb(cost)])
    runner.close()
    friend.close()


R5 = {n: f"00000000-0000-0000-0000-0000000009{i:02d}" for i, n in enumerate(("lou", "ivy", "ned"), 20)}


def run_review5_tests(conn, t):
    """Review 5: a call follows a replaced offseason sim (9), the week and offer updates recheck the clock last (13), the
    sponsors page shows only offers the player can sign and says when slots are full (10)."""
    check, as_user, as_admin, call_kw = t.check, t.as_user, t.as_admin, t.call_kw
    runner, friend = connect(conn), connect(conn)
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
    for name, uid in R5.items():
        conn.execute("insert into auth.users (id, email) values (%s, %s) on conflict do nothing", [uid, name + "@x.com"])

    def player(name, level, year):
        return str(conn.execute("""insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight,
            status, level, team, class_year, public_id, sliders, slider_ranges) values (%s, %s, 'Q', 5, 'PG', 74, 180, 'active', %s,
            'ALB', %s, %s, '{"threes": 0}', '{"threes": {"lo": -1, "hi": 1}}') returning id""",
            [R5[name], name.title(), level, year, "p_" + name + "00000"[: 8 - len(name)]]).fetchone()[0])

    def sim(season, kind, status, seq):
        return conn.execute("""insert into cv2_sims (season, kind, status, seq, scheduled_at)
            values (%s, %s, %s, %s, now() + interval '1 day') returning id""", [season, kind, status, seq]).fetchone()[0]

    lou, ivy, ned = player("lou", "college", 3), player("ivy", "prep", 1), player("ned", "pro", 2)

    # finding 9: an offseason sim that failed and was replaced takes its draft calls along
    first = sim(2060, "offseason", "scheduled", 80)
    as_user(conn, R5["lou"])
    call_kw(conn, "cv2_declare_early", declare_flag=True, for_player=lou)
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'failed' where id = %s", [first])
    again = sim(2060, "offseason", "scheduled", 80)
    got = conn.execute("select declare_early, declare_sim_id from cv2_players where id = %s", [lou]).fetchone()
    check("a draft call follows the offseason sim that replaced a failed one", got == (True, again), str((got, first, again)))
    conn.execute("update cv2_players set declare_early = false, declare_sim_id = null where id = %s", [lou])
    got = conn.execute("select declare_early from cv2_players where id = %s", [lou]).fetchone()[0]
    check("an admin clears a call by clearing both fields", got is False, str(got))
    conn.execute("update cv2_sims set kind = 'regular' where id = %s", [again])

    def held(name, who, sql, params, lock, lock_params):
        as_admin(conn)
        conn.execute("update cv2_sims set scheduled_at = clock_timestamp() + interval '0.6 seconds' where id = %s", [again])
        runner.execute("begin")
        runner.execute(lock + " for update", lock_params)
        out = {}

        def go():
            try:
                friend.execute(sql, params)
                out["got"] = "accepted"
            except psycopg.Error as e:
                out["got"] = str(e)
        as_user(friend, R5[who])
        th = threading.Thread(target=go)
        th.start()
        time.sleep(1.0)
        runner.execute("commit")
        th.join(5)
        friend.execute("reset role")
        check(name, "about to run" in out.get("got", ""), out.get("got"))
        as_admin(conn)
        conn.execute("update cv2_sims set scheduled_at = now() + interval '1 day' where id = %s", [again])

    # finding 13: a save or pick that waits on a row it rewrites, after the sim lock, is refused past the cutoff
    conn.execute("insert into cv2_player_week (player_id, sim_id, sliders) values (%s, %s, '{}')", [ivy, again])
    held("a week save that waited on its row past the cutoff is refused", "ivy",
         "select public.cv2_set_week(focus => null, for_player => %s, expected_sim => %s)", [ivy, again],
         "select 1 from cv2_player_week where player_id = %s and sim_id = %s", [ivy, again])
    pick, other = [conn.execute("insert into cv2_college_offers (player_id, team, sim_id) values (%s, %s, %s) returning id",
                                [ivy, team, again]).fetchone()[0] for team in ("STA", "UNI")]
    held("a college pick that waited on another offer past the cutoff is refused", "ivy",
         "select public.cv2_pick_college(%s, %s)", [pick, ivy], "select 1 from cv2_college_offers where id = %s", [other])

    # finding 10: the sponsors page offers only what the player can sign, and says when every slot is taken
    as_admin(conn)
    for key, level, status in (("q:old", "college", "offered"), ("q:now", "pro", "offered"), ("q:a", "pro", "active"),
                               ("q:b", "pro", "active")):
        conn.execute("""insert into cv2_brand_deals (key, player_id, brand_id, name, level, pay, sims, sims_left, status)
            values (%s, %s, 'zap', 'Zap', %s, 1, 4, 4, %s)""", [key, ned, level, status])
    as_user(conn, R5["ned"])
    page = conn.execute("select public.cv2_fans_page('p_ned00000')").fetchone()[0]
    check("the sponsors page leaves out offers from an old level", [o["key"] for o in page.get("offers", [])] == ["q:now"],
          str([o["key"] for o in page.get("offers", [])]))
    check("the sponsors page says when every slot is taken", page.get("slots_full") is True, str(page.get("slots_full")))

    as_admin(conn)
    runner.close()
    friend.close()


R6 = {"rex": "00000000-0000-0000-0000-000000000930"}
FINISH = "select public.cv2_finish_sim(%s, %s, %s, %s, %s)"
FINISH6 = "select public.cv2_finish_sim(%s, %s, %s, %s, %s, %s)"


def run_review6_tests(conn, t):
    """Review 6: the runner's claim binds the row it planned, by database time (2); finish moves a next sim that would
    open too briefly (1); a move ask that waited past the cutoff is refused (9)."""
    check, expect_error, as_user, as_admin = t.check, t.expect_error, t.as_user, t.as_admin
    runner, friend = connect(conn), connect(conn)
    as_admin(conn)
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
    conn.execute("insert into auth.users (id, email) values (%s, 'rex@x.com') on conflict do nothing", [R6["rex"]])
    rex = str(conn.execute("""insert into cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight,
        status, level, team, move_eligible, fans, mood) values (%s, 'Rex', 'Q', 5, 'PG', 74, 180, 'active', 'pro', 'ALB', true,
        500, 45) returning id""", [R6["rex"]]).fetchone()[0])

    def sim(seq, at):
        return conn.execute(f"""insert into cv2_sims (season, kind, number, status, seq, scheduled_at)
            values (2070, 'regular', %s, 'scheduled', %s, {at}) returning id, scheduled_at""", [seq, seq]).fetchone()

    def row(sid):
        return conn.execute("select status, scheduled_at, summary ->> 'run' from cv2_sims where id = %s", [sid]).fetchone()

    def claim(sid, seq, at, run="r1", early=300, force=False):
        return conn.execute("select (public.cv2_claim_sim(%s, 2070, 'regular', %s, %s, %s, %s, %s, %s)).status",
                            [sid, seq, seq, at, run, early, force]).fetchone()[0]

    # finding 2: the claim checks the plan and the clock in the database
    a, a_at = sim(1, "clock_timestamp() + interval '1 hour'")
    expect_error(conn, "a claim an hour early is refused", "not_due",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 1, 1, %s, 'r1')", [a, a_at])
    conn.execute("update cv2_sims set scheduled_at = scheduled_at + interval '1 day' where id = %s", [a])
    expect_error(conn, "a claim for a deadline that moved is refused", "changed",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 1, 1, %s, 'r1')", [a, a_at])
    conn.execute("update cv2_sims set status = 'failed' where id = %s", [a])
    b, b_at = sim(1, "clock_timestamp() + interval '1 minute'")
    expect_error(conn, "a claim for a replaced sim is refused", "not_scheduled",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 1, 1, %s, 'r1')", [a, a_at])
    expect_error(conn, "a claim with another seq is refused", "changed",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 1, 9, %s, 'r1')", [b, b_at])
    as_user(friend, R6["rex"])
    friend.execute("begin")
    friend.execute("select public.cv2_set_week(focus => null, for_player => %s, expected_sim => %s)", [rex, b])
    runner.execute("set lock_timeout = '300ms'")
    try:
        runner.execute("select public.cv2_claim_sim(%s, 2070, 'regular', 1, 1, %s, 'r1')", [b, b_at])
        check("the claim waits for a week save in flight", False, "claimed under an open save")
    except errors.LockNotAvailable:
        check("the claim waits for a week save in flight", True)
    friend.execute("rollback")
    friend.execute("reset role")
    runner.execute("reset lock_timeout")
    check("a claim inside the early allowance goes", claim(b, 1, b_at) == "running" and row(b)[2] == "r1", str(row(b)))
    c, c_at = sim(2, "clock_timestamp() - interval '1 minute'")
    expect_error(conn, "no claim while another sim runs", "other_running",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 2, 2, %s, 'r2')", [c, c_at])

    # finding 1: a crash before finish left the next sim past its cutoff; finish gives it a real window again
    expect_error(conn, "only the run that claimed a sim finishes it", "not_owner", FINISH,
                 [b, "r9", "done", Jsonb({}), None])
    expect_error(conn, "a sim that is not running cannot be finished", "not_running", FINISH,
                 [c, "r1", "done", Jsonb({}), None])
    expect_error(conn, "finish refuses a next time under six hours out", "bad_next", FINISH,
                 [b, "r1", "done", Jsonb({"games": 1}), "now"])
    check("a refused finish leaves the sim running", row(b)[0] == "running", str(row(b)))
    later = conn.execute("select clock_timestamp() + interval '1 day'").fetchone()[0]
    got = conn.execute(FINISH, [b, "r1", "done", Jsonb({"games": 1}), later]).fetchone()[0]
    check("finish moves a next sim that would open too briefly", got["moved"] is True and got["next_id"] == c
          and row(c)[1] == later and row(b)[0] == "done" and row(b)[2] == "r1", str((got, row(b), row(c))))
    expect_error(conn, "the old plan for the moved sim no longer claims", "changed",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 2, 2, %s, 'r2')", [c, c_at])
    expect_error(conn, "the moved sim is not due", "not_due",
                 "select public.cv2_claim_sim(%s, 2070, 'regular', 2, 2, %s, 'r2')", [c, later])
    check("an owner's early run can force the claim", claim(c, 2, later, run="r2", force=True) == "running", str(row(c)))
    d, d_at = sim(3, "clock_timestamp() + interval '10 hours'")
    got = conn.execute(FINISH, [c, "r2", "done", Jsonb({}), None]).fetchone()[0]
    check("finish leaves a next sim with a full window alone", got["moved"] is False and row(d)[1] == d_at, str((got, row(d))))
    for role in ("anon", "authenticated"):
        for fn in ("cv2_claim_sim(bigint, int, text, int, int, timestamptz, text, int, boolean)",
                   "cv2_finish_sim(bigint, text, text, jsonb, timestamptz, bigint)"):
            ok = conn.execute("select has_function_privilege(%s, %s, 'execute')", [role, "public." + fn]).fetchone()[0]
            check(f"{role} cannot call {fn.split('(')[0]}", ok is False, str(ok))

    # finding 9: an ask that waited on another lock past the cutoff is refused and costs nothing
    conn.execute("update cv2_settings set value = 'true' where key = 'moves_enabled'")
    conn.execute("update cv2_sims set scheduled_at = clock_timestamp() + interval '0.6 seconds' where id = %s", [d])
    runner.execute("begin")
    runner.execute("lock table cv2_move_requests in share mode")
    out = {}

    def go():
        try:
            friend.execute("select public.cv2_request_move(for_player => %s)", [rex])
            out["got"] = "accepted"
        except psycopg.Error as e:
            out["got"] = str(e)
    as_user(friend, R6["rex"])
    th = threading.Thread(target=go)
    th.start()
    time.sleep(1.0)
    runner.execute("commit")
    th.join(5)
    friend.execute("reset role")
    as_admin(conn)
    cost = conn.execute("select fans, mood from cv2_players where id = %s", [rex]).fetchone()
    check("a move ask that waited past the cutoff is refused and costs nothing",
          "about to run" in out.get("got", "") and cost == (500, 45), str((out.get("got"), cost)))
    conn.execute("update cv2_settings set value = 'false' where key = 'moves_enabled'")
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
    runner.close()
    friend.close()


def run_review7_tests(conn, t):
    """Review 7: finish checks the next sim the runner checkpointed and gives it a time if it has none (4); a claim fills
    a missing seq (5)."""
    check, expect_error = t.check, t.expect_error
    t.as_admin(conn)
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
    top = conn.execute("select coalesce(max(seq), 0) from cv2_sims").fetchone()[0]
    a = conn.execute("""insert into cv2_sims (season, kind, number, status, scheduled_at)
        values (2080, 'regular', 1, 'scheduled', clock_timestamp()) returning id""").fetchone()[0]
    at = conn.execute("select scheduled_at from cv2_sims where id = %s", [a]).fetchone()[0]
    got = conn.execute("select (public.cv2_claim_sim(%s, 2080, 'regular', 1, null, %s, 'r7')).seq", [a, at]).fetchone()[0]
    check("a claim gives a sim with no seq the next one", got == top + 1, str((got, top)))

    nxt = conn.execute("""insert into cv2_sims (season, kind, number, status, seq)
        values (2080, 'regular', 2, 'scheduled', %s) returning id""", [top + 2]).fetchone()[0]
    later = conn.execute("select clock_timestamp() + interval '1 day'").fetchone()[0]
    status = "select status from cv2_sims where id = %s"
    expect_error(conn, "finish refuses when the scheduled sim is not the one checkpointed", "bad_next", FINISH6,
                 [a, "r7", "done", Jsonb({}), later, nxt + 100])
    expect_error(conn, "finish refuses a next sim with no time and no good new time", "bad_next", FINISH6,
                 [a, "r7", "done", Jsonb({}), None, nxt])
    check("a refused finish leaves the sim running", conn.execute(status, [a]).fetchone()[0] == "running")
    got = conn.execute(FINISH6, [a, "r7", "done", Jsonb({}), later, nxt]).fetchone()[0]
    at = conn.execute("select scheduled_at from cv2_sims where id = %s", [nxt]).fetchone()[0]
    check("finish gives the checkpointed next sim with no time the new time", got["moved"] is True and at == later, str((got, at)))

    b = conn.execute("""update cv2_sims set status = 'running', summary = '{"run": "r8"}' where id = %s returning id""",
                     [nxt]).fetchone()[0]
    conn.execute("insert into cv2_sims (season, kind, number, status, seq) values (2080, 'regular', 3, 'failed', %s)", [top + 3])
    expect_error(conn, "finish refuses when the checkpointed next sim failed and none is scheduled", "bad_next", FINISH6,
                 [b, "r8", "done", Jsonb({}), later, b + 1])
    check("that refused finish leaves the sim running", conn.execute(status, [b]).fetchone()[0] == "running")
    n = conn.execute("select count(*) from pg_proc where proname = 'cv2_finish_sim'").fetchone()[0]
    check("there is one cv2_finish_sim", n == 1, str(n))
    conn.execute("update cv2_sims set status = 'done' where status in ('scheduled', 'running')")
