"""Several seasons through the real season, store, exporter and event code with a fake game: one friend
goes prep, college, pro; points are paid once; a crash mid-record resumes cleanly."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.adapters import hub as hubmod  # noqa: E402
from cv.adapters import outbound  # noqa: E402
from cv.adapters.content import load_content  # noqa: E402
from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.adapters.store import EngineStore  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.season.calendar import CalendarState  # noqa: E402
from cv.season.constants import POTENTIAL_OF  # noqa: E402
from cv.season.util import rng_for  # noqa: E402
from cv.store import JsonStore, MemoryGateway  # noqa: E402
from cv.store.rows import SKILLS  # noqa: E402

LOG = []
QUIET = dict(sleep=lambda s: None, log=LOG.append)
FRIEND_DB_ID = "3f98e277-1111-4222-8333-444455556666"
TEAMS = {"prep": 4, "college": 4, "pro": 4}


def build_universe():
    uni = {"calendar": CalendarState(season=2030).to_dict(), "teams": {}, "players": {}, "slots": {}, "ledger": {}, "journal": {},
           "deals": {}, "offers": {}, "declares": [], "recorded": {}, "last_day": {}, "db": {"sims": {}}, "outbox": {},
           "events": [], "news": [], "awards_seen": [], "sim_no_global": 0}
    rng = rng_for("e2e-universe")
    from cv.season.generate import new_player
    for league, count in TEAMS.items():
        uni["slots"][league] = {}
        for t in range(count):
            tid = f"{league[:3].upper()}{t}"
            uni["teams"][tid] = {"id": tid, "league": league, "city": f"{league.title()}ville{t}", "nickname": f"Mice{t}",
                                 "name": f"{league.title()}ville{t} Mice{t}", "abbr": tid, "color": "#336699", "prestige": 40 + 5 * t,
                                 "wins": 0, "losses": 0}
            uni["slots"][league][tid] = [{"fid": 900 + 10 * len(uni["teams"]) + k, "name": f"Spare {tid}{k}", "first": "Spare",
                                          "last": f"{tid}{k}", "dob": f"1/{k + 1}/2012", "height": 70, "weight": 160,
                                          "claimed_by": None} for k in range(3)]
            for slot in range(12):
                age = {"prep": 14, "college": 18, "pro": 22}[league] + slot % 4
                p = new_player(rng, league, age, slot % 4 + 1 if league != "pro" else slot + 1)
                p.update(team=tid, height=75, weight=190)
                uni["players"][p["id"]] = p
    return uni


def friend_row():
    ratings = {k: 45 for k in SKILLS}
    ratings.update(JumpShot=62, **{"3pShot": 58, "3pUsage": 35, "Fouling": 30})
    return {"id": FRIEND_DB_ID, "first_name": "Cheezey", "last_name": "Junior", "jersey": 7, "position": "SG", "height_in": 76,
            "weight": 190, "avatar": {"skin": "s5"}, "status": "pending", "level": "prep", "team": None, "ratings": ratings,
            "sliders": {"threes": 1}, "points": 0, "path": None, "college_pick": None}


class SyntheticFeed:
    """Plays days without a game: results are made up from a seed, one box line per friend per sim."""

    def __init__(self):
        self.record, self.day, self.season = {}, {}, None

    def read(self, league, result, uni, friends):
        season = uni["calendar"]["season"]
        if season != self.season:
            self.season, self.record, self.day = season, {}, {}
        rng = rng_for("feed", season, league, self.day.get(league, 0))
        teams = sorted(t for t, team in uni["teams"].items() if team["league"] == league)
        data = {"games": [], "box": {}, "box_ids": {}, "standings": {}, "ratings": {}, "awards": [], "weekly": [], "news": [], "depth_ids": {},
                "champion": None, "playoff_wins": {}, "last_day": self.day.get(league, 0)}
        for _ in range(result.days_simmed):
            self.day[league] = self.day.get(league, 0) + 1
            order = rng.sample(teams, len(teams))
            for home, away in zip(order[::2], order[1::2]):
                hs, as_ = rng.randint(70, 120), rng.randint(70, 120)
                data["games"].append({"id": f"g{self.day[league]}{home}", "day": self.day[league], "home": home, "away": away,
                                      "home_score": hs, "away_score": as_, "phase": "regular"})
                for tid, won in ((home, hs > as_), (away, as_ > hs)):
                    row = self.record.setdefault(tid, {"w": 0, "l": 0, "streak": ""})
                    row["w" if won else "l"] += 1
                    row["streak"] = ("W" if won else "L") + str(int(row["streak"][1:] or 0) + 1 if row["streak"][:1] == ("W" if won else "L") else 1)
                for pid, who in friends.items():
                    team = who["team"]
                    if team in (home, away):
                        pts = rng.randint(6, 38)
                        line = {"min": 30, "pts": pts, "reb": rng.randint(2, 12), "ast": rng.randint(1, 11), "stl": 1, "blk": 0,
                                "tov": 2, "team": team, "opp": away if team == home else home, "win": (hs > as_) == (team == home)}
                        data["box"].setdefault(who["name"], []).append(line)
                        data["box_ids"].setdefault(who["fid"], []).append(line)
                        data["box_ids"].setdefault(str(int(who["fid"]) + 1), []).append(dict(line, team="elsewhere", pts=99))
        data["standings"] = {tid: dict(row) for tid, row in self.record.items()}
        if uni["calendar"]["phase"] == "playoffs" and league == "pro" and friends:
            who = next(iter(friends.values()))
            data["awards"] = [{"award": "Most Valuable Player", "name": "Someone Else", "fid": who["fid"], "group": "major", "league": league},
                              {"award": "Sixth Man", "name": who["name"], "fid": "1", "group": "major", "league": league}]
        return data


class Writer:
    def __init__(self):
        self.applied = []

    def apply(self, save_dir, league, changes):
        for c in changes:
            self.applied.append((league, c.kind, c.payload["pid"]))
        return [c.id for c in changes]


def setup(**env):
    cfg = rfakes.make_config(**{"CV_REGULAR_DAYS": "28", "CV_PRESEASON_DAYS": "28", "CV_PUBLISH": "0", "CV_HTML_EXPORT": "0", **env})
    hubmod.reset_hubs()
    clock = {"now": datetime(2030, 10, 1, 19, 30, tzinfo=timezone.utc)}
    gateway = MemoryGateway([friend_row()])
    hub = hubmod.install_hub(cfg, hubmod.Hub(cfg, kv=JsonStore(cfg.data_dir / "store"), gateway=gateway,
                                             content=load_content(cfg.repo), feed=SyntheticFeed(), clock=lambda: clock["now"]))
    gateway.nodes[FRIEND_DB_ID] = {n["id"] for n in hub.content["raw_tree"]["nodes"] if n["level"] == "prep" and n["path"] == "core"}
    hub._uni = build_universe()
    hub.save()
    svc = rfakes.make_services(cfg, season=SeasonAdapter(cfg), store=EngineStore(cfg), writer=Writer(), exporter=SiteExporter(cfg))
    return cfg, hub, gateway, svc, clock


def act_as_the_player(gateway):
    sim = next((sid for sid, s in gateway.sims.items() if s["status"] == "scheduled"), None)
    if sim is None:
        return
    pid = FRIEND_DB_ID
    offers = sorted(c for (s, p, c) in gateway.offers if s == sim and p == pid)
    gateway.weeks[(pid, sim)] = {"training_focus": "shooting", "challenge_id": offers[0] if offers else None, "sliders": {"threes": 1}}
    for deal in gateway.deals.values():
        if not deal["resolved"] and not deal["answer"]:
            gateway.answer(deal["id"], deal["options"][0]["id"])
    gateway.settings_data["sims_paused"] = False


def run_once(svc, hub, gateway, clock, crash=False):
    clock["now"] += timedelta(days=1)
    act_as_the_player(gateway)
    code = daily.run_daily(svc, force=True, **QUIET)
    if code:
        print("\n".join(map(str, LOG[-6:])))
    return code


def friend(hub):
    return hub.uni["players"]["p_3f98e277"]


def test_seasons_end_to_end():
    cfg, hub, gateway, svc, clock = setup()
    levels, seen_keys = [], []
    crashed = declared = False
    original = outbound.sync_out
    for run in range(1, 80):
        if run == 7 and not crashed:
            def boom(*args, **kwargs):
                raise rfakes.Crash()
            outbound.sync_out = boom
            try:
                run_once(svc, hub, gateway, clock)
                raise AssertionError("expected a crash")
            except rfakes.Crash:
                crashed = True
            finally:
                outbound.sync_out = original
            hub._uni = None
            hubmod.get_hub(cfg)._uni = None
            assert cfg.journal_path.exists(), "the crash left a journal to resume"
        assert run_once(svc, hub, gateway, clock) == 0
        f = friend(hub)
        if f["level"] not in levels:
            levels.append(f["level"])
        if f["level"] != "pro" and f["class_year"] == 1 and hub.uni["calendar"]["phase"] in ("regular",):
            pass
        nxt = next((s for s in gateway.sims.values() if s["status"] == "scheduled"), {})
        if f["level"] == "college" and nxt.get("kind") == "offseason" and not declared:  # a call counts for its own sim
            gateway.players[FRIEND_DB_ID].update(declare_early=True, declare_sim_id=nxt["id"])
            declared = True
        if hub.uni["calendar"]["phase"] == "offseason" and f["level"] != "pro":
            f["class_year"], f["age"] = 4, 17 if f["level"] == "prep" else 21
            hub.save()  # the next run adopts the saved universe, so a test edit must be saved like any other
        if hub.uni["calendar"]["season"] >= 2033 and hub.uni["calendar"]["phase"] == "preseason":
            break
    assert levels == ["prep", "college", "pro"], levels
    assert any(u.get("declare_early") is False for _, u in gateway.updates), "the declaration it read was cleared"
    assert gateway.players[FRIEND_DB_ID]["declare_early"] is False, "the offseason clears declare_early and pushes it"
    f = friend(hub)
    kinds = [(league, kind) for league, kind, pid in svc.writer.applied if pid == f["id"]]
    assert ("prep", "stamp") in kinds and ("college", "stamp") in kinds and ("pro", "stamp") in kinds
    assert ("prep", "vacate") in kinds and ("college", "vacate") in kinds and ("prep", "sync") in kinds
    assert f["save"]["league"] == "pro" and f["history"][0]["to"] == "college" and f["history"][-1]["to"] == "pro"

    pays = [k for (pid, k) in gateway.ledger if k.endswith(":sim_pay")]
    sims_run = [s for s in gateway.sims.values() if s["status"] == "done"]
    assert len(pays) == len(set(pays)) == len(sims_run), f"each sim pays once, even across the crash: {len(pays)} {len(sims_run)}"
    assert gateway.balances[FRIEND_DB_ID] == sum(e["delta"] for e in gateway.ledger.values())
    assert any(e["reason"] == "prestige" for e in gateway.ledger.values()), "promotion pays prestige points"
    assert any(e["reason"] == "award" for e in gateway.ledger.values()), "season awards pay in the offseason sim"
    award_keys = [k for (pid, k) in gateway.ledger if ":award:" in k]
    assert any("Most Valuable Player" in k for k in award_keys), "awards match the friend by his save id"
    assert not any("Sixth Man" in k for k in award_keys), "a same-named player's award is not his"
    assert f["career"]["best_pts"] < 99, "box lines of another id or team never land on the friend"

    results = [r for r in gateway.results.values()]
    assert results and any(r["passed"] for r in results) and all("progress" in r["detail"] for r in results)
    deals = list(gateway.deals.values())
    assert deals and any(d["resolved"] for d in deals) and all(d["result"]["status"] in ("answered", "expired") for d in deals if d["resolved"])

    events = hub.events.read()
    ids = [e["id"] for e in events]
    assert len(ids) == len(set(ids)), "no event is written twice, crash or not"
    types = {e["type"] for e in events}
    wanted = {"sim_started", "sim_finished", "recap", "card_dealt", "challenge_result", "signing_day_start", "signing",
              "draft_start", "draft_pick", "draft_end", "award", "milestone"}
    assert wanted <= types, wanted - types
    recap = next(e for e in events if e["type"] == "recap")["payload"]
    assert recap["headline"] and recap["leagues"] and recap["situation"]
    drafts, current = [], None
    for e in events:
        if e["type"] == "draft_start":
            current = []
        elif e["type"] == "draft_pick":
            current.append(e["payload"]["pick"])
        elif e["type"] == "draft_end":
            drafts.append(current)
    assert drafts and all(picks == sorted(picks) and len(set(picks)) == len(picks) for picks in drafts), drafts
    assert any(drafts), "somebody was drafted"
    universe = json.loads((cfg.web_data_dir / "universe.json").read_text())
    assert universe["season"] == hub.uni["calendar"]["season"] and [l["key"] for l in universe["leagues"]] == ["prep", "college", "pro"]
    assert universe["next_sim_at"] and all(l["teams"] for l in universe["leagues"]), "written from engine state with no HTML"
    draft = json.loads((cfg.web_data_dir / "draft.json").read_text())
    assert draft["big_board"] and draft["results"] and draft["signing_day"]
    assert (cfg.web_data_dir / "game" / "tree.json").exists() and (cfg.web_data_dir / "content" / "challenges.json").exists()
    assert gateway.news, "news rows are written"
    assert f["respec_until"] and f["ratings"]["JumpShot"] > 62 and f["tendencies"]["3pUsage"] > 35
    assert any(s["status"] == "scheduled" and s["scheduled_at"] for s in gateway.sims.values())


def test_leagues_in_different_phases_end_to_end():
    cfg, hub, gateway, svc, clock = setup(CV_REGULAR_DAYS_PRO="60", CV_REGULAR_DAYS_COLLEGE="44", CV_PLAYOFF_DAYS="14")
    start = hub.uni["calendar"]["season"]
    seen = []
    for _ in range(40):
        assert run_once(svc, hub, gateway, clock) == 0
        seen.append((hub.uni["calendar"]["season"], dict(hub.uni["calendar"]["leagues"])))
        if hub.uni["calendar"]["season"] > start:
            break
    assert hub.uni["calendar"]["season"] == start + 1, "the season rolls over once all three leagues are done"
    phases = [c for c in svc.game.calls if c[0] == "phase"]
    by_league = {k: [(c[2], c[3]) for c in phases if c[1] == f"CV_{k.title()}"] for k in ("prep", "college", "pro")}
    assert by_league["prep"][:3] == [("preseason", 28), ("regular", 14), ("regular", 14)] and by_league["prep"][3] == ("playoffs", 14)
    assert by_league["college"][1:4] == [("regular", 14), ("regular", 14), ("regular", 16)], by_league["college"]
    assert [d for k, d in by_league["pro"] if k == "regular"] == [14, 14, 14, 18] and by_league["pro"][-2][0] == "playoffs"
    assert max(d for c in phases for d in [c[3]] if c[2] == "regular") < 2 * 14, "the last regular sim stretches"
    mixed = [c for c in phases if c[2] == "playoffs"]
    assert mixed and all(c[4] is not None or c[2] != "regular" for c in phases)
    assert any(len({l["phase"] for l in leagues.values()}) > 1 for _, leagues in seen), "leagues sat in different phases"
    assert hub.uni["calendar"]["leagues"] == {k: {"phase": "preseason", "day": 0} for k in ("prep", "college", "pro")}


if __name__ == "__main__":
    test_seasons_end_to_end()
    test_leagues_in_different_phases_end_to_end()
    print("ok test_e2e_fake_game")
