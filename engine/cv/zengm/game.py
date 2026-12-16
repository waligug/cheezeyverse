"""GameDriver for ZenGM: rosters come straight from the universe, results land in world.json."""
from __future__ import annotations

import gzip
import json
import shutil
from pathlib import Path

from ..adapters.hub import get_hub
from ..adapters.teams import team_rows
from ..season import training, traits, trust
from . import awards, extras, playoffs, world as wd
from .mapping import sim_player, sim_ratings
from .sim import NodeRunner, line_of, sim_dir
from .source import write_source

CPU_SID_START = 100000
SEAT_FID_START = 50000
SEATS = 4
DRESSED = 15
WEEK = 7


def overall(p):
    r = sim_ratings(p)
    return sum(r.values()) / len(r)


class ZenGMGame:
    def __init__(self, config, hub=None, runner=None):
        self.config = config
        self._hub = hub
        self.runner = runner or NodeRunner(sim_dir(config))
        self.active = None
        self.world = None

    @property
    def hub(self):
        if self._hub is None:
            self._hub = get_hub(self.config)
        return self._hub

    def ensure_running(self):
        pass

    def healthy(self):
        return True

    def close(self, force=False):
        self.active, self.world = None, None

    def key_for(self, save_name):
        for league in self.config.leagues:
            if league.save_name == save_name:
                return league.key
        raise KeyError(f"no league uses the save {save_name}")

    def load(self, save_name):
        self.active = self.key_for(save_name)
        self.world = wd.load(self.config.save_dir(self.active))

    def save(self):
        return wd.save(self.config.save_dir(self.active), self.world)

    def export_html(self):
        out = Path(self.config.save_dir(self.active)) / "html"
        write_source(out, self.world, self.hub.uni)
        return out

    def teams(self, key):
        return league_teams(self.hub, key)

    def prepare_save(self, key):
        """A league's world.json must exist before the runner backs it up and marks it, and every team keeps a few
        open seats: a friend's seat id is his id in the box scores."""
        self.ensure_seats(key)
        if wd.load(self.config.save_dir(key)) is None:
            self.world = None
            self.active = key
            self.current_world(key)
            self.save()
            self.close()

    def ensure_seats(self, key, wanted=SEATS):
        ensure_seats(self.hub, key, wanted)

    def current_world(self, key):
        uni = self.hub.uni
        season = uni["calendar"]["season"]
        if self.world is not None and self.world["league"] != key:
            self.world = wd.load(self.config.save_dir(key))
        if self.world is None or self.world["season"] != season:
            old = self.world
            lengths = {"preseason": self.config.preseason_for(key), "regular": self.config.regular_for(key)}
            self.world = wd.new_season(key, season, self.teams(key), lengths)
            for old_pbp in (Path(self.config.save_dir(key)) / "pbp").glob("*"):
                if old_pbp.name.isdigit() and int(old_pbp.name) < season - 1:
                    shutil.rmtree(old_pbp, ignore_errors=True)
            if old:
                self.world["champions"] = old.get("champions", [])
                self.world["sids"] = old.get("sids", {})
                self.world["career"] = wd.add_career(old.get("career"), old["stats"], old["players"])
                self.world["history"] = (old.get("history", []) + [{"season": old["season"], "stats": old["stats"],
                                                                    "players": old["players"]}])[-1:]
        self.world.setdefault("sids", {})
        if "rivals" not in self.world:
            for t in self.world["teams"]:
                t["style"] = extras.style_for(t["id"], season)
            self.world.update(rivals=extras.rivals(self.world["teams"]), injuries={}, highlights=[])
        return self.world

    def sid(self, world, p):
        save = p.get("save") or {}
        if p.get("friend") and save.get("league") == world["league"] and save.get("fid") is not None:
            return int(save["fid"])
        sids = world["sids"]
        if p["id"] not in sids:
            sids[p["id"]] = CPU_SID_START + len(sids)
        return sids[p["id"]]

    def rosters(self, world):
        uni, key = self.hub.uni, world["league"]
        out = {t["id"]: [] for t in world["teams"]}
        last = {int(s): e for s, e in (world.get("history") or [{}])[-1].get("stats", {}).items()} if world.get("history") else {}
        sliders = (getattr(self.hub, "content", None) or {}).get("sliders")
        for p in uni["players"].values():
            if p.get("status") != "active" or p.get("level") != key or p.get("team") not in out:
                continue
            if p.get("friend") and (p.get("save") or {}).get("league") != key:
                continue
            trust.sync_team(p)
            if p.get("friend") and sliders:  # this sim's sliders on the base, not the ones settled last sim
                training.apply_tendencies(p, sliders)
            sid = self.sid(world, p)
            out[p["team"]].append((p, sid))
            prior = last.get(sid)
            world["players"][str(sid)] = {
                "uni": p["id"], "name": p["name"], "pos": p.get("pos", ""), "age": p.get("age"), "height": p.get("height"),
                "weight": p.get("weight"), "team": p["team"], "friend": bool(p.get("friend")), "number": p.get("jersey") or 0,
                "rookie": (p.get("class_year") or 1) == 1, "exp": max(0, (p.get("class_year") or 1) - 1),
                "ratings": {**p.get("ratings", {}), **p.get("tendencies", {})}, "potentials": dict(p.get("potentials", {})),
                "dob": p.get("dob") or (p.get("save") or {}).get("dob"), "hometown": p.get("hometown", ""),
                "nationality": p.get("nationality") or "", "contract": list(p.get("contract") or []),
                "last_eff": awards.eff(prior) / max(1, prior["gp"]) if prior and prior.get("gp") else None}
        for tid in out:
            out[tid].sort(key=lambda ps: (-overall(ps[0]) * trust.pt_factor(ps[0]), ps[1]))
            out[tid] = out[tid][:DRESSED]
        return out

    def team_input(self, world, tid, roster, rivalry):
        style = next(t for t in world["teams"] if t["id"] == tid).get("style") or {}
        players = []
        for n, (p, sid) in enumerate(roster):
            sp = traits.apply(extras.apply_nodes(sim_player(p, sid), p.get("nodes")), p, extras.node_push(p.get("nodes")))
            sp["tend"]["three"] = round(sp["tend"]["three"] * style.get("three", 1.0), 3)
            sp["injured"] = str(sid) in world["injuries"]
            sp["pt"] = round((0.75 if n >= style.get("depth", 10) else 1.25 if rivalry and n < 5 else 1) * trust.pt_factor(p), 3)
            players.append(sp)
        return {"id": tid, "pace": style.get("pace", 1.0), "players": players}

    def run_phase(self, kind, days=0, days_left=None, on_day=None, league=None):
        key = league or self.active
        world = self.current_world(key)
        if kind == "offseason":
            world["day"] += days
            return days
        for _ in range(days):
            day = world["day"] + 1
            self.sim_day(world, day, kind)
            world["day"] = day
            if on_day:
                on_day(day)
        return days

    def sim_day(self, world, day, kind):
        if kind == "playoffs":
            if world["playoffs"] is None and not wd.unplayed(world, "regular"):
                world["season_awards"] = awards.season_awards(world) + world.get("contest_awards", [])
                playoffs.start(world, day)
            playoffs.schedule_day(world, day)
        todays = [g for g in world["schedule"] if g["day"] == day and str(g["gid"]) not in world["results"]]
        if todays:
            self.play(world, todays)
        if kind == "regular" and day >= world["first_regular"] + (world["first_playoff"] - world["first_regular"]) // 2 \
                and world.get("allstar") is None and hasattr(self.runner, "contests"):
            self.all_star(world, day)
        if kind == "regular" and (day - world["first_regular"] + 1) % WEEK == 0:
            pow_ = awards.player_of_week(world, day - WEEK + 1, day)
            if pow_:
                world["weekly"].append(pow_)

    def all_star(self, world, day):
        healthy = [(p, sid) for roster in self.rosters(world).values() for p, sid in roster if str(sid) not in world.get("injuries", {})]
        rated = [(p, sid, sim_ratings(p)) for p, sid in healthy]
        entrant = lambda p, sid, r: {"pid": sid, "name": p["name"], "tid": world["players"].get(str(sid), {}).get("team", ""), "tp": r["tp"], "dnk": r["dnk"],
                                     "jmp": r["jmp"], "hgt": r["hgt"]}
        three = sorted(rated, key=lambda x: (-x[2]["tp"], x[1]))[:4]
        dunk = sorted(rated, key=lambda x: (-(x[2]["dnk"] + 2 * x[2]["jmp"]), x[1]))[:4]
        out = self.runner.contests({"season": world["season"], "seed": f"{world['season']}:{world['league']}:allstar",
                                    "three": [entrant(*x) for x in three], "dunk": [entrant(*x) for x in dunk]})
        world["allstar"] = {"day": day, **out}
        won = []
        for key, award in (("three", "Three-Point Contest Winner"), ("dunk", "Slam Dunk Contest Winner")):
            contest = out.get(key)
            if contest and contest.get("winner") is not None:
                sid = contest["players"][contest["winner"]]["pid"]
                won.append({"award": award, "group": "contest", "tier": 0, "sid": sid,
                            "pos": world["players"].get(str(sid), {}).get("pos", "")})
                world.setdefault("highlights", []).append({"gid": None, "day": day, "kind": "all_star", "sids": [sid],
                                            "text": f"{contest['players'][contest['winner']]['name']} won the {award.rsplit(' ', 1)[0].lower()}"})
        world["contest_awards"] = won
        world["season_awards"] = [a for a in world.get("season_awards", []) if a["group"] != "contest"] + won

    def play(self, world, games):
        world.setdefault("injuries", {})
        world.setdefault("highlights", [])
        rosters = self.rosters(world)
        payload = {"rules": world["rules"]["zengm"], "playoffs": games[0]["phase"] == "playoffs",
                   "season": world["season"], "injuryRate": extras.INJURY_RATE, "pbp": True, "games": []}
        for g in games:
            rivalry = extras.is_rivalry(world, g)
            payload["games"].append({
                "gid": g["gid"], "day": g["day"], "seed": f"{world['season']}:{world['league']}:{g['gid']}",
                "neutral": bool(g.get("neutral")),
                "home": self.team_input(world, g["home"], rosters[g["home"]], rivalry),
                "away": self.team_input(world, g["away"], rosters[g["away"]], rivalry)})
        nodes = {sid: (p.get("nodes"), traits.injury_scale(p)) for roster in rosters.values() for p, sid in roster}
        for g, res in zip(games, self.runner(payload)):
            self.file_game(world, g, res, nodes)

    def file_game(self, world, g, res, nodes=None):
        teams = {t["id"]: t for t in res["teams"]}
        result = {"home": teams[g["home"]]["pts"], "away": teams[g["away"]]["pts"], "ot": res.get("overtimes", 0)}
        world["results"][str(g["gid"])] = result
        box = {"teams": []}
        for tid in (g["home"], g["away"]):
            side = teams[tid]
            lines = []
            for p in side["players"]:
                line = line_of(p["stat"])
                lines.append({"sid": p["id"], "name": p["name"], "pos": world["players"].get(str(p["id"]), {}).get("pos", ""),
                              "line": line})
                line["grade"] = extras.grade(line)
                if g["phase"] != "preseason":
                    self.add_totals(world, p["id"], tid, line, g["phase"])
                if p.get("injured") and str(p["id"]) not in world["injuries"]:
                    world["injuries"][str(p["id"])] = extras.new_injury(
                        world, p["id"], g["gid"], world["league"], extras.injury_scale(*(nodes or {}).get(p["id"], (None,))))
                if str(p["id"]) in world["injuries"]:  # hurt in this game or out with it, so a DNP is not the coach
                    line["injury"] = world["injuries"][str(p["id"])].get("type") or "Injury"
            box["teams"].append({"tid": tid, "qtrs": side["qtrs"], "players": lines})
        everyone = [p for s in box["teams"] for p in s["players"] if p["line"]["min"] > 0]
        winner = g["home"] if result["home"] > result["away"] else g["away"]
        mine = [p for s in box["teams"] if s["tid"] == winner for p in s["players"] if p["line"]["min"] > 0] or everyone
        if mine:
            star = max(mine, key=lambda p: (extras.game_score(p["line"]), -p["sid"]))
            box["pog"], star["line"]["pog"] = star["sid"], True
        world["boxes"][str(g["gid"])] = box
        extras.tick_injuries(world, g, None)
        world["highlights"] = (world["highlights"] + extras.highlights(world, g, box, res.get("clutch"), result))[-300:]
        if res.get("pbp"):
            folder = Path(self.config.save_dir(world["league"])) / "pbp" / str(world["season"])
            folder.mkdir(parents=True, exist_ok=True)
            with gzip.open(folder / f"{g['gid']}.json.gz", "wt", encoding="utf-8") as fh:
                json.dump(res["pbp"], fh, separators=(",", ":"))
        if g["phase"] == "playoffs":
            playoffs.after_game(world, g, result)
            po = world["playoffs"]
            if po["done"] and not any(c["season"] == world["season"] for c in world["champions"]):
                wins = {s[x]["team"]: s[x]["wins"] for s in po["rounds"][-1]["series"] for x in ("a", "b")}
                world["champions"].insert(0, {"season": world["season"], "champion": po["champion"],
                                              "runner_up": po["runner_up"], "champion_wins": wins[po["champion"]],
                                              "opponent_wins": wins[po["runner_up"]], "mvp": awards.finals_mvp(world)})

    def add_totals(self, world, sid, tid, line, phase):
        if not line.get("played", line.get("min", 0) > 0):  # the same rule as traits: 0.4 minutes is a game played
            return
        book = world["stats"] if phase == "regular" else world.setdefault("playoff_stats", {})
        t = book.setdefault(str(sid), {k: 0 for k in wd.TOTALS})
        t["team"] = tid
        t["gp"] += 1
        for k in wd.TOTALS:
            if k != "gp":
                t[k] += line.get(k, 0)



def league_teams(hub, key):
    uni = hub.uni
    order = [t["id"] for t in team_rows(hub.config.repo).get(key, [])]
    mine = [t for t in uni["teams"].values() if t["league"] == key]
    mine.sort(key=lambda t: (order.index(t["id"]) if t["id"] in order else len(order), t["id"]))
    return [{"id": t["id"], "name": t["name"], "division": t.get("division", 0), "ref": str(n + 1)}
            for n, t in enumerate(mine)]


def ensure_seats(hub, key, wanted=SEATS):
    """Every team in `key` keeps `wanted` open (unclaimed) reserve seats, so a friend can always be seated. They
    must exist before pull_friends places anybody - on the very first run they did not, and every friend bounced."""
    uni = hub.uni
    slots = uni.setdefault("slots", {}).setdefault(key, {})
    taken = {s.get("fid") for seats in uni["slots"].values() for team in seats.values() for s in team}
    fid = max([SEAT_FID_START - 1, *(f for f in taken if isinstance(f, int) and f >= SEAT_FID_START)]) + 1
    added = False
    for t in league_teams(hub, key):
        seats = slots.setdefault(t["id"], [])
        while sum(1 for s in seats if not s.get("claimed_by")) < wanted:
            n = len(seats) + 1
            seats.append({"fid": fid, "name": f"Open Seat {t['id']}{n}", "first": "Open", "last": f"Seat {t['id']}{n}",
                          "dob": f"1/{n}/2000", "height": 74, "weight": 185, "claimed_by": None})
            fid += 1
            added = True
    if added:
        hub.save()
    return added
