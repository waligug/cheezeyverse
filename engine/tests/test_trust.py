import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import trust  # noqa: E402

FOCUSES = {"finishing": {"ratings": ["InsideScoring"]}, "rebounding": {"ratings": ["DReb", "OReb"]},
           "post_d": {"ratings": ["PostDefense"]}, "shooting": {"ratings": ["JumpShot"]}}


def line(**kw):
    base = {"min": 10, "pts": 4, "reb": 2, "ast": 1, "stl": 0, "blk": 0, "tov": 1, "pf": 1, "fgm": 2, "fga": 4,
            "tpm": 0, "tpa": 0, "ftm": 0, "fta": 0, "oreb": 0, "gs": 0, "team": "WET", "day": 1, "fid": "77"}
    return dict(base, **kw)


def friend(**kw):
    base = {"id": "p1", "name": "Gravy Jones", "friend": True, "level": "prep", "pos": "PF", "team": "WET",
            "game_log": [line(min=0, pts=0) for _ in range(6)], "ratings": {"InsideScoring": 30}}
    return dict(base, **kw)


def tov_ask(games=2, value=2, sim_id="s1"):
    return {"kind": "game", "id": "tov", "stat": "tov", "op": "<=", "value": value, "games": games, "sim_id": sim_id,
            "text": f"Keep it to {value} turnovers or fewer across your next {games} games"}


def test_practice_alone_cannot_carry_a_benched_player_high():
    p = friend()
    seen = []
    for n in range(15):
        sim = f"s{n}"
        ask = trust.deal_ask(p, sim, FOCUSES, 2)
        assert ask["kind"] == "practice", "a man who never plays is asked to practice"
        trust.settle_sim(p, [line(min=0, pts=0, day=2 * n), line(min=0, pts=0, day=2 * n + 1)],
                         {"scores": [], "days": [2 * n, 2 * n + 1]}, {"focus": ask["focus"]}, sim)
        seen.append(p["trust"])
    assert seen[-1] > trust.START, "doing everything the coach asks still opens a path off the bench"
    assert max(seen) <= trust.PRACTICE_CAP, f"practice alone stays modest, got {seen}"
    assert trust.pt_factor(p) <= 1.02


def average_career(seed, sims=30):
    import random
    rng = random.Random(seed)

    def game(day):
        m = rng.randint(17, 25)
        fga = sum(rng.random() < 0.36 for _ in range(m))
        fgm = sum(rng.random() < 0.45 for _ in range(fga))
        return line(min=m, fga=fga, fgm=fgm, pts=2 * fgm, reb=sum(rng.random() < 0.17 for _ in range(m)),
                    ast=sum(rng.random() < 0.09 for _ in range(m)), tov=sum(rng.random() < 0.06 for _ in range(m)),
                    pf=sum(rng.random() < 0.08 for _ in range(m)), day=day)

    p = friend(game_log=[game(-k) for k in range(12)])
    seen, kinds = [], []
    for n in range(sims):
        ask = trust.deal_ask(p, f"s{n}", FOCUSES, 2)
        kinds.append(ask["kind"])
        lines = [game(2 * n), game(2 * n + 1)]
        peers = {"scores": sorted(trust.game_score(game(0)) for _ in range(60)), "days": [2 * n, 2 * n + 1]}
        trust.settle_sim(p, lines, peers, {"focus": ask.get("focus", "shooting")}, f"s{n}")
        p["game_log"] = (p["game_log"] + lines)[-15:]
        seen.append(p["trust"])
    return seen, kinds


def test_an_average_player_doing_every_ask_does_not_run_away():
    runs = [average_career(seed) for seed in range(4, 12)]
    assert all(kinds.count("game") >= 15 for _, kinds in runs), "the coach mostly judges real games"
    settled = [sum(seen[10:]) / 20 for seen, _ in runs]
    assert 52 < sum(settled) / len(settled) < 72, f"average play earns about 'Trusted', not the top: {settled}"
    assert max(max(seen) for seen, _ in runs) < 92, "even a lucky average run stays off the ceiling"


def test_practice_ask_is_paid_once():
    p = friend()
    ask = trust.deal_ask(p, "s1", FOCUSES, 2)
    rows, pay = trust.settle_sim(p, [line(min=0, pts=0)], None, {"focus": ask["focus"]}, "s1")
    paid = [r for r in rows if r["amount"] > 0]
    assert len(paid) == 1 and paid[0]["reason"] == "ask", f"one act, one reward: {rows}"
    assert pay == trust.PRACTICE_POINTS < trust.ASK_POINTS


def test_skipping_the_practice_ask_is_charged_once():
    p = friend()
    trust.deal_ask(p, "s1", FOCUSES, 2)
    rows, _ = trust.settle_sim(p, [line(min=0, pts=0)], None, {}, "s1")
    assert [r["reason"] for r in rows if r["amount"] < 0] == ["ask"], rows


def test_no_focus_without_a_practice_ask_costs_a_point_and_a_focus_earns_nothing():
    p = friend(ask=None)
    rows, _ = trust.settle_sim(p, [line(min=0, pts=0)], None, {}, "s1")
    assert [(r["reason"], r["amount"]) for r in rows] == [("practice", trust.NO_SHOW)]
    rows, _ = trust.settle_sim(p, [line(min=0, pts=0)], None, {"focus": "finishing"}, "s2")
    assert not [r for r in rows if r["amount"] > 0]


def test_ask_is_judged_on_exactly_the_games_it_promised():
    p = friend(ask=tov_ask())
    four = [line(tov=1, day=d) for d in (1, 2, 3, 4)]
    rows, pay = trust.settle_sim(p, four, {"scores": [], "days": [1, 2, 3, 4]}, {}, "s1")
    ask = next(r for r in rows if r["reason"] == "ask")
    assert ask["passed"] is True and "2 in 2 games" in ask["text"], ask
    assert pay == trust.ASK_POINTS


def test_ask_counts_team_games_he_was_not_dressed_for():
    p = friend(ask={**tov_ask(), "stat": "reb", "op": ">=", "value": 4, "id": "reb"})
    mine = [line(reb=3, day=2), line(reb=5, day=3)]
    passed, what = trust.judge_ask(p["ask"], mine, {}, [1, 2, 3])
    assert passed is False and "3 in" in what, "game one counts as a zero, game three is past the ask"


def test_ask_is_called_off_when_the_team_plays_fewer_games():
    p = friend(ask=tov_ask(games=3))
    before = 50
    rows, pay = trust.settle_sim(p, [line(tov=0, day=1)], {"scores": [], "days": [1]}, {"focus": "finishing"}, "s1")
    ask = next(r for r in rows if r["reason"] == "ask")
    assert ask["passed"] is None and ask["amount"] == 0 and pay == 0
    assert "called off" in ask["text"]
    assert p["trust"] == before


def test_ask_without_a_known_schedule_uses_his_first_games():
    passed, what = trust.judge_ask(tov_ask(), [line(tov=1, day=4), line(tov=1, day=3), line(tov=5, day=5)], {})
    assert passed is True and "2 in 2 games" in what


def test_peer_sample_is_unbiased_and_skips_his_own_lines():
    box = {f"z{n}": [line(pts=0, fgm=0, fga=0, tov=0, reb=0, ast=0, pf=0, fid=str(n), team="ALB")] for n in range(200)}
    box.update({f"f{n}": [line(pts=5, fgm=2, fga=2, tov=0, reb=0, ast=0, pf=0, fid=str(1000 + n), team="ALB")]
                for n in range(40)})
    mine = [line(pts=0, fgm=0, fga=0, tov=0, reb=0, ast=0, pf=0, fid="77", day=3)]
    box["me"] = mine
    sample = trust.peer_sample(box, mine, "77", "WET")
    assert len(sample["scores"]) <= trust.PEER_KEEP
    delta, detail = trust.form_delta(mine, sample)
    assert delta == 0 and detail["peers"] == 0, f"a median game is a median game: {delta} {detail}"
    assert sample["days"] == [3]
    solo = trust.peer_sample({"me": mine}, mine, "77", "WET")
    assert solo["scores"] == [], "his own games are not his peers"


def test_peer_sample_keeps_quantiles_when_thinned():
    box = {f"p{n}": [line(pts=(n * 37) % 900, fid=str(5000 + n), team="ALB")] for n in range(900)}
    scores = trust.peer_sample(box, [line(fid="77")], "77", "WET")["scores"]
    assert len(scores) == trust.PEER_KEEP and scores == sorted(scores)
    full = sorted(trust.game_score(l) for ls in box.values() for l in ls)
    for q in (1, 2, 3):
        assert abs(scores[q * len(scores) // 4] - full[q * len(full) // 4]) <= 5, "quartiles survive thinning"


def test_garbage_minutes_count_less_than_real_minutes():
    peers = {"scores": [float(n % 5) for n in range(40)], "days": []}
    short, _ = trust.form_delta([line(min=2, pts=12, fgm=6, fga=6)], peers)
    full, _ = trust.form_delta([line(min=30, pts=12, fgm=6, fga=6), line(min=30, pts=12, fgm=6, fga=6)], peers)
    assert 0 <= short <= 1 and full == trust.FORM_CAP[1], (short, full)


def test_new_team_resets_before_rosters_and_logs_the_real_change():
    p = friend(trust=100, trust_team="WET", team="ALB", ask=tov_ask(sim_id="s2"))
    p["ask"]["team"] = "WET"
    assert trust.pt_factor(p) < 1.06, "the new coach never sees the old trust"
    moved = trust.sync_team(p)
    assert moved == -30 and p["trust"] == 70 and p["trust_team"] == "ALB"
    assert p["ask"] is None, "the old coach's ask goes with him"
    assert p["trust_log"][-1] == {"reason": "new_team", "amount": -30, "text": p["trust_log"][-1]["text"]}
    assert trust.sync_team(p) == 0, "only once"
    rows, _ = trust.settle_sim(p, [], None, {"focus": "x"}, "s2")
    assert "new_team" not in [r["reason"] for r in rows], "it belonged to the sim before, shown there once"


def test_roster_pick_settles_a_team_change_first():
    from types import SimpleNamespace
    from cv.zengm.game import ZenGMGame
    me = friend(trust=100, trust_team="WET", team="ALB", status="active", save={"league": "prep", "fid": 7},
                ask=dict(tov_ask(), team="WET"), trust_last={"sim_id": "s1", "from": 100, "rows": [], "trust": 100})
    cpu = {"id": "c1", "name": "Cpu", "status": "active", "level": "prep", "team": "ALB", "ratings": {}}
    game = ZenGMGame(None, hub=SimpleNamespace(uni={"players": {"p1": me, "c1": cpu}}), runner=object())
    world = {"league": "prep", "teams": [{"id": "ALB"}], "players": {}, "sids": {}}
    game.rosters(world)
    assert me["trust"] == 70 and me["trust_team"] == "ALB" and me["ask"] is None
    assert trust.pt_factor(me) == 1.024 and "trust_team" not in cpu
    assert [(r["reason"], r["amount"]) for r in trust.public(me)["last"]["rows"]] == [("new_team", -30)]
    rows, _ = trust.settle_sim(me, [], None, {"focus": "x"}, "s2")
    assert "new_team" not in [r["reason"] for r in rows]


def test_public_view_shows_a_pending_new_coach():
    p = friend(trust=100, trust_team="WET", team="ALB", ask=dict(tov_ask(), team="WET"),
               trust_last={"sim_id": "s1", "from": 100, "rows": [], "trust": 100})
    view = trust.public(p)
    assert view["trust"] == 70 and view["ask"] is None
    assert view["last"]["rows"][-1]["reason"] == "new_team" and view["last"]["rows"][-1]["amount"] == -30
    assert p["trust"] == 100, "the page never changes the save"


def test_free_agency_does_not_reset_and_first_team_is_free():
    p = friend(trust=80, trust_team="WET", team=None)
    assert trust.sync_team(p) == 0 and p["trust_team"] == "WET"
    p["team"] = "WET"
    assert trust.sync_team(p) == 0 and p["trust"] == 80
    q = friend(trust=80)
    assert trust.sync_team(q) == 0 and q["trust_team"] == "WET"


def test_pt_swing_is_modest():
    assert trust.pt_factor({"friend": True, "trust": 100}) == 1.06
    assert trust.pt_factor({"friend": True, "trust": 0}) == 0.94
    assert trust.pt_factor({"friend": False, "trust": 100}) == 1.0


def test_form_reason_names_level_period_and_peer_group():
    p = friend(level="prep")
    peers = {"scores": [5.8] * 20, "days": [1, 2]}
    rows, _ = trust.settle_sim(p, [line(min=20, pts=3, day=1), line(min=22, pts=3, day=2)], peers, {"focus": "shooting"}, "s1")
    form = next(r for r in rows if r["reason"] == "form")
    assert "Last sim your game score averaged" in form["text"] and "over 2 games." in form["text"]
    assert "The middle score was 5.8 for other Prep games within 5 minutes of your average." in form["text"]


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if failed else 0)
