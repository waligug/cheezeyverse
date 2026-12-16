def run(gw, check, count, pids):
    a, b = pids
    gw.claim_as("contract-run")
    gw.set_setting("sims_paused", True)
    check("settings round trip", gw.settings().get("sims_paused") is True)
    sid = gw.schedule_sim("regular", 1, 1, "2020-01-01T19:00:00+00:00")  # in the past: due by the database clock
    check("schedule is idempotent", gw.schedule_sim("regular", 1, 1, "2020-01-02T19:00:00+00:00", 3) == sid)
    check("begin takes the scheduled sim", gw.begin_sim("regular", 1, 1, seq=3) == sid)
    check("begin again returns the running sim", gw.begin_sim("regular", 1, 1, seq=3) == sid)
    live = {p["id"]: p for p in gw.live_players()}
    check("live players listed with nodes and points", set(live) == {a, b} and live[a]["points"] == 5 and "nodes" in live[a])
    entry = {"player_id": a, "key": "s1:%s:sim_pay" % a, "reason": "sim_pay", "delta": 12}
    check("ledger applies once", gw.add_ledger(sid, [entry]) == 1 and gw.add_ledger(sid, [entry]) == 0)
    spend = {"player_id": a, "key": "s1:%s:big_spend" % a, "reason": "spend", "delta": -500}
    try:
        gw.add_ledger(sid, [spend])
        check("a debit below zero is refused, not clamped", False)
    except Exception as exc:
        check("a debit below zero is refused, not clamped", "below zero" in str(exc), str(exc))
    fine = {"player_id": a, "key": "s1:%s:small_spend" % a, "reason": "spend", "delta": -17}
    gw.add_ledger(sid, [fine])
    after = {p["id"]: p for p in gw.live_players()}
    check("balance follows the ledger", after[a]["points"] == 0)
    check("one ledger row per key", count("cv2_point_ledger") == 2)
    offer = {"player_id": a, "challenge_id": "c1", "tier": "easy", "text": "Score 10", "stat_check": {"stat": "pts"}}
    gw.put_challenge_offers(sid, [offer])
    gw.put_challenge_offers(sid, [offer])
    check("offers stored once", count("cv2_challenge_offers") == 1)
    res = {"player_id": a, "challenge_id": "c1", "tier": "easy", "passed": False, "points": 0, "detail": {"progress": 3}}
    gw.put_challenge_results(sid, [res])
    gw.put_challenge_results(sid, [dict(res, passed=True, points=5)])
    check("results upsert", count("cv2_challenge_results") == 1)
    deal = {"player_id": a, "card_id": "k1", "title": "T", "body": "B", "options": [{"id": "x", "label": "X"}],
            "dealt_sim_id": sid, "deadline_seq": 4}
    ids = gw.put_deals([deal])
    again = gw.put_deals([deal])
    check("deal stored once with a stable id", ids == again and count("cv2_choice_card_deals") == 1 and ids[(a, "k1")])
    open_deals = {p["id"]: p for p in gw.live_players()}[a]["deals"]
    check("open deal shows on the player", [d["card_id"] for d in open_deals] == ["k1"])
    gw.resolve_deals([{"id": ids[(a, "k1")], "result": {"status": "auto"}}])
    check("resolved deal leaves the open list", {p["id"]: p for p in gw.live_players()}[a]["deals"] == [])
    offer_row = {"player_id": a, "team": "Duke", "sim_id": sid, "pitch": "Come", "details": {}}
    gw.put_college_offers([offer_row])
    gw.put_college_offers([offer_row])
    check("college offer stored once", count("cv2_college_offers") == 1)
    board = [{"rank": 1, "player_id": a, "game_player_id": None, "name": "A", "grade": {"overall": 70}}]
    picks = [{"round": 1, "pick": 1, "team": "Duke", "player_id": a, "game_player_id": None, "name": "A"}]
    gw.put_draft(1, "prep", board, picks)
    gw.put_draft(1, "prep", board, picks)
    check("draft rewrite is harmless", count("cv2_draft_picks") == 1 and count("cv2_draft_board") == 1)
    news = {"key": "n1", "kind": "recap", "headline": "H", "player_id": a, "data": {"x": 1}, "sim_id": sid}
    gw.add_news([news, news])
    check("news once per key", count("cv2_news") == 1)
    gw.update_players({a: {"level": "college", "team": "Duke", "ratings": {"JumpShot": 55}}})
    check("player update lands", {p["id"]: p for p in gw.live_players()}[a]["team"] == "Duke")
    gw.finish_sim(sid, "done", {"games": 3, "run": "contract-run"})
    gw.schedule_sim("regular", 1, 2, None)
    nxt = gw.begin_sim("regular", 1, 2)
    check("a finished sim is not reused", nxt != sid)
    check("week map is empty", gw.week(nxt) == {})
