"""Asks the calendar what is due, then files what happened as journaled steps."""
from __future__ import annotations

from ..runner.protocols import Step
from ..season import calendar as cal
from ..season import journal as jr
from ..season import moves
from ..season import postsim
from ..season import progression as prog
from ..season import stories
from ..season.seats import league_teams
from ..season.states import place_name
from ..season.util import rng_for
from . import friends as fr
from . import fans_io, ingest, leagueclock, outbound, phases
from .hub import get_hub
from .season_begin import ensure_sim_begun

CONTEXT_FOR_NEXT = {"playoffs": "playoffs", "offseason": "offseason"}


class SeasonAdapter:
    def __init__(self, config):
        self.hub = get_hub(config)
        self.config = config
        content = self.hub.content
        self.progress = prog.ProgressionConfig(seed=self.hub.seed, tree=content["tree"], training=content["training"],
                                               sliders=content["sliders"], height_per_inch=content.get("height_per_inch"),
                                               contracts=getattr(config, "engine", "fbpb3") == "zengm")

    @property
    def calendar(self):
        """Config lengths per league, replaced by what each league's own schedule said at planning time."""
        cfg, config = cal.CalendarConfig(self.config.days_per_sim, self.config.playoff_days, self.config.offseason_days,
                                         tuple((l.key, self.config.preseason_for(l.key), self.config.regular_for(l.key))
                                               for l in self.config.leagues)), self.config
        for key, row in self.hub.uni.get("season_days", {}).items():
            if key in cfg.keys():
                cfg = cfg.with_lengths(key, row.get("preseason"), row.get("regular"))
        return cfg

    def state(self):
        return cal.CalendarState.from_dict(self.hub.uni["calendar"])

    def refresh_lengths(self, state):
        uni = self.hub.uni
        found = {}
        for key, here in cal.positions(state, self.calendar).items():
            pre, reg = leagueclock.lengths_from(leagueclock.read_clock(self.config, key), here["phase"], here["day"])
            if pre or reg:
                found[key] = {"preseason": pre, "regular": reg, "source": "schedule", "phase": here["phase"]}
        uni["season_days"] = found

    def next_step(self, leagues):
        uni = self.hub.uni
        state = self.state()
        self.refresh_lengths(state)
        while cal.phase_complete(state, self.calendar):
            state = cal.advance_phase(state, self.calendar)
            uni["calendar"] = state.to_dict()
        plan = cal.plan_sim(state, self.calendar)
        acting = tuple(k for k in leagues if k in plan.legs)
        left = {k: self.calendar.length(k, leg["phase"]) - leg["start"] for k, leg in plan.legs.items()}
        step = Step(plan.sim_id, plan.phase, plan.days, acting, {k: left[k] for k in acting},
                    f"season {plan.season} {plan.phase} {plan.sim_no}",
                    {k: plan.legs[k]["phase"] for k in acting}, {k: plan.legs[k]["days"] for k in acting})
        uni["planned"] = {"key": step.key, "kind": step.kind, "number": plan.sim_no, "season": plan.season}
        self.hub.save()
        return step

    def peek_next(self, state):
        state = cal.apply_sim(state, cal.plan_sim(state, self.calendar))
        while cal.phase_complete(state, self.calendar):
            state = cal.advance_phase(state, self.calendar)
        plan = cal.plan_sim(state, self.calendar)
        return state, {"key": plan.sim_id, "phase": plan.phase, "season": plan.season, "number": plan.sim_no}

    def record_step(self, step, results):
        hub = self.hub
        uni = hub.uni
        if uni["recorded"].get(step.key):
            return
        uni["now"] = uni.get("now_for", {}).get(step.key) or hub.now().isoformat(timespec="seconds")
        uni.setdefault("now_for", {})[step.key] = uni["now"]
        fr.pull_friends(hub)
        ensure_sim_begun(hub)
        fans_io.pull(hub)
        plan, after, next_plan, sims_before = self._plans(step)
        run_id = f"rec:{step.key}"
        once = lambda name, fn: jr.run_step(uni, run_id, name, {"step": step.key, "name": name}, fn, hub.save)
        once("ingest", lambda work: self._ingest(work, step, results, plan))
        sim = uni["sims"][step.key]
        sim.update(sim_id=step.key, next_sim_id=next_plan["key"], sims_in_season=sims_before + 1,
                   contexts=self._contexts(plan, next_plan), player_ctx=sim["ctx"],
                   pays_awards=plan.phase == "offseason", league_phases={k: leg["phase"] for k, leg in plan.legs.items()})
        content = dict(hub.content, filler=lambda card, player, u: self._fill_values(player, u), progress=self.progress)
        postsim.process_sim(uni, sim, sim["boxes"], sim["flags"], content, hub.save)
        once("phase", lambda work: self._phase(work, step, plan, sim))
        once("stories", lambda work: self._stories(work, step, plan, sim))
        once("advance", lambda work: self._advance(work, plan, after))
        self._publish(step, next_plan, results)
        uni["recorded"][step.key] = True
        for row in jr.mirror_rows(uni["journal"], f"rec:{step.key}"):
            hub.kv.put("journal", row["key"], row["data"])
        hub.pulled = False
        hub.save()

    def _plans(self, step):
        uni = self.hub.uni
        saved = uni.setdefault("rec", {}).get(step.key)
        if saved is None:
            state = self.state()
            plan = cal.plan_sim(state, self.calendar)
            if plan.sim_id != step.key:
                raise RuntimeError(f"the calendar is at {plan.sim_id}, not {step.key}")
            after, next_plan = self.peek_next(state)
            saved = uni["rec"][step.key] = {"plan": plan.__dict__ | {}, "after": after.to_dict(), "next": next_plan,
                                            "sims_before": state.sims_in_season}
            for old in list(uni["rec"])[:-3]:
                del uni["rec"][old]
            self.hub.save()
        plan = cal.SimPlan(**saved["plan"])
        return plan, cal.CalendarState.from_dict(saved["after"]), saved["next"], saved["sims_before"]

    def _ingest(self, work, step, results, plan):
        sim = ingest.ingest(work, step, self.hub.feed, results)
        work.setdefault("sims", {})[step.key] = sim
        work["sim_no_global"] = work.get("sim_no_global", 0) + 1
        sim["sim_no_global"] = work["sim_no_global"]
        for old in list(work["sims"])[:-3]:
            del work["sims"][old]
        return {"games": len(sim["games"])}

    def _contexts(self, plan, next_plan):
        out = []
        if next_plan["phase"] in CONTEXT_FOR_NEXT:
            out.append(CONTEXT_FOR_NEXT[next_plan["phase"]])
        if plan.phase == "preseason" and next_plan["phase"] == "regular":
            out.append("preseason")
        return out

    def _fill_values(self, player, uni):
        rng = rng_for(self.hub.seed, "fill", player["id"], uni.get("sim_no_global", 0))
        rivals = [p for p in uni["players"].values() if p["level"] == player["level"] and p["id"] != player["id"] and p["status"] == "active"]
        others = [t for t in league_teams(uni, player["level"]) if t != player.get("team")]
        coach = rng.choice(("Duffy", "Marsh", "Okoye", "Reyes", "Lindqvist", "Hale", "Brandt", "Castillo"))
        return {"name": player["name"], "coach": f"Coach {coach}", "city": place_name(player.get("hometown")) or "Wheel City",
                "team": stories.full_name(uni["teams"][rng.choice(others)]) if others else "",
                "rival": rng.choice(rivals)["name"] if rivals else "the other guy"}

    def _phase(self, work, step, plan, sim):
        playoff = [k for k, leg in plan.legs.items() if leg["phase"] == "playoffs" and k in step.leagues]
        if plan.phase == "regular" and plan.completes_phase:
            phases.finish_regular(work, self.progress, self.hub)
        if playoff:
            phases.finish_playoffs(work, sim, playoff)
            moves.make_offers(work, self.progress, playoff)
        elif plan.phase == "offseason":
            phases.run_offseason(work, self.progress, self.hub)
        return {}

    def _stories(self, work, step, plan, sim):
        from .announce import build_events
        build_events(work, self.hub, step, plan, sim)
        return {}

    def _advance(self, work, plan, after):
        work["calendar"] = after.to_dict()
        return {}

    def _publish(self, step, next_plan, results):
        hub, uni = self.hub, self.hub.uni
        outbound.sync_out(hub, step, next_plan, {"days": {k: r.days_simmed for k, r in results.items()},
                                                 "games": len(uni["sims"][step.key]["games"])})
        outbound.flush_events(hub)
