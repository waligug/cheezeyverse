"""The daily run as a resumable state machine: every stage checks the journal first."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from ..driver.errors import SeasonBoundary, WrongLeague
from ..driver.saves import file_mark
from . import backup
from .adapters import NotConfigured, Services
from .control import RunnerState, today_string
from .journal import Journal, JournalCorrupt, league_plan
from .protocols import ApplyResult, LeagueResult

SIM_KIND = {"playoffs": "playoff"}
EXIT_OK, EXIT_FAILED, EXIT_FATAL, EXIT_BUSY = 0, 1, 2, 3
NO_RETRY = (NotConfigured, SeasonBoundary, WrongLeague, JournalCorrupt)


class Fatal(Exception):
    pass


def _tuple(value):
    return tuple(value) if value else None


class Execution:
    def __init__(self, svc: Services, journal: Journal, log=print):
        self.svc, self.j, self.log = svc, journal, log
        self.cfg, self.step = svc.config, journal.step
        self.run_dir = self.cfg.backups_dir / journal.data["run_id"]

    def save_dir(self, key):
        return self.cfg.save_dir(key)

    def dat(self, key):
        return self.save_dir(key) / getattr(self.cfg, "save_file", "league.dat")

    def recover(self) -> dict:
        plans = {}
        for key in self.step.leagues:
            mark = file_mark(self.dat(key))
            plan = league_plan(self.j, key, mark, _tuple(self.j.info("prepared", key).get("mark")))
            if plan == "reapply":
                self.svc.game.close()
                backup.restore(self.j.info("backup", key)["path"], self.save_dir(key))
                self.j.reset("guard_before", "apply", "prepared", "sim", "save", "guard_after", "html", league=key)
                self.log(f"{key}: restored the pre-run backup, will apply again")
                plan = "fresh"
            elif plan == "restore_and_sim":
                self.svc.game.close()
                backup.restore(self.j.info("prepared", key)["path"], self.save_dir(key))
                self.j.reset("sim", "save", "guard_after", "html", league=key)
                self.j.done("prepared", key, mark=list(file_mark(self.dat(key))))
                self.log(f"{key}: restored the prepared copy, will sim again")
                plan = "sim"
            plans[key] = plan
        return plans

    def prepare(self, key: str) -> None:
        j = self.j
        ready = getattr(self.svc.game, "prepare_save", None)
        if ready:
            ready(key)
        if not j.is_done("backup", key):
            j.begin("backup", key)
            dest = backup.backup_save(self.save_dir(key), self.run_dir)
            j.done("backup", key, path=str(dest))
        self.protect(key, "before")
        if not j.is_done("apply", key):
            self.apply(key)
        if not j.is_done("prepared", key):
            j.begin("prepared", key)
            snap = backup.snapshot_prepared(self.save_dir(key), self.run_dir / "prepared")
            j.done("prepared", key, path=str(snap), mark=list(file_mark(self.dat(key))))

    def applied_this_run(self) -> set:
        return {i for k in self.step.leagues for i in self.j.info("apply", k).get("ids", [])}

    def apply(self, key: str) -> None:
        j, svc = self.j, self.svc
        changes = svc.store.pending_changes(key)
        landed = self.applied_this_run()
        ready = [c for c in changes if not (c.payload or {}).get("needs")
                 or any(i.startswith(c.payload["needs"]) for i in landed)]
        held = [c.id for c in changes if c not in ready]
        j.begin("apply", key, ids=[c.id for c in ready])
        broken = None
        try:
            result = svc.writer.apply(self.save_dir(key), key, ready) if ready else []
        except Exception as exc:
            broken, result = f"{type(exc).__name__}: {exc}", []
        if not isinstance(result, ApplyResult):
            result = ApplyResult(list(result), {})
        failed = dict(result.failed)
        unproven = [c.id for c in ready if c.id not in result.applied and c.id not in failed]
        if broken or unproven:
            self.svc.game.close()
            backup.restore(j.info("backup", key)["path"], self.save_dir(key))
            failed = {c.id: failed.get(c.id, broken or "the writer could not prove this change") for c in ready}
            applied = []
            j.reset("guard_before", league=key)
            self.protect(key, "before")
        else:
            applied = list(result.applied)
        j.done("apply", key, ids=applied, failed=failed, held=held)
        self.mark(key)
        describe = getattr(svc.store, "describe", lambda cid: {})
        for cid, error in sorted(failed.items()):
            who = describe(cid) or {}
            self.alert(f"apply:{cid}", step="apply", league=key, player_id=who.get("player_id"), name=who.get("name"),
                       error=f"{who.get('name') or cid} was not written into the {key} save: {error}")
        if held:
            self.log(f"{key}: held until the destination save takes them: {held}")

    def protect(self, key: str, when: str) -> None:
        guard, stage = self.svc.guard, f"guard_{when}"
        if guard is None or self.j.is_done(stage, key):
            return
        self.j.begin(stage, key)
        close = None if self.cfg.write_with_game_open else self.svc.game.close
        try:
            report = guard.protect(self.save_dir(key), key, when, close)
        except Exception as exc:
            report = {"failed": [{"error": f"the roster guard broke on {key}: {type(exc).__name__}: {exc}"}]}
        for n, item in enumerate(report.get("failed", [])):
            self.alert(f"guard:{when}:{key}:{item.get('player_id') or n}", step="guard", league=key, **item)
        counts = {k: (len(v) if isinstance(v, list) else v) for k, v in report.items()
                  if k in ("restored", "released", "reseated", "moved", "defanged", "failed")}
        self.j.done(stage, key, **counts)
        if any(counts.values()):
            self.log(f"{key} roster guard ({when}): {counts}")

    def alert(self, key: str, **payload) -> None:
        self.svc.events.emit("sim_failed", f"{self.step.key}:{key}", sim_id=self.step.key, resumable=True, **payload)

    def sim(self, key: str) -> None:
        j, game, step = self.j, self.svc.game, self.step
        started = time.monotonic()
        j.begin("sim", key)
        game.load(self.cfg.league(key).save_name)
        days = game.run_phase(step.kind_for(key), step.days_for(key), step.days_left.get(key), league=key)
        j.begin("save", key, days=days)
        path = game.save()
        j.done("save", key, days=days, seconds=round(time.monotonic() - started, 1),
               mark=list(file_mark(path)))

    def html(self, key: str) -> None:
        if not self.cfg.html_export or self.step.kind_for(key) == "offseason" or self.j.is_done("html", key):
            return
        self.j.begin("html", key)
        self.svc.game.load(self.cfg.league(key).save_name)
        out = self.svc.game.export_html()
        self.j.done("html", key, dir=str(out))

    def mark(self, key: str) -> None:
        info = self.j.info("apply", key)
        if info.get("ids") and not info.get("marked"):
            self.svc.store.mark_applied(key, info["ids"])
        self.j.done("apply", key, marked=True)

    def record(self, key: str) -> None:
        if self.j.is_done("record", key):
            return
        self.mark(key)
        self.j.done("record", key)

    def results(self) -> dict:
        out = {}
        for key in self.step.leagues:
            save, apply = self.j.info("save", key), self.j.info("apply", key)
            out[key] = LeagueResult(key, self.cfg.league(key).save_name, save.get("days", 0),
                                    save.get("seconds", 0.0), self.j.info("html", key).get("dir"),
                                    apply.get("ids", []))
        return out

    def run(self) -> None:
        j, svc, step = self.j, self.svc, self.step
        j.attempt()
        plans = self.recover()
        if any(p == "fresh" for p in plans.values()) and not self.cfg.write_with_game_open:
            svc.game.close()
        for key in reversed(step.leagues):
            if plans[key] == "fresh":
                self.prepare(key)
                plans[key] = "sim"
        for key, plan in plans.items():
            if plan == "sim":
                self.sim(key)
            if plan in ("sim", "record_only"):
                self.protect(key, "after")
                self.html(key)
        for key in step.leagues:
            self.record(key)
        results = self.results()
        if not j.is_done("season_recorded"):
            j.begin("season_recorded")
            svc.season.record_step(step, results)
            j.done("season_recorded")
        if not j.is_done("exported"):
            j.begin("exported")
            svc.exporter.export(step, results, self.cfg.web_data_dir)
            j.done("exported")
        if not j.is_done("notified"):
            svc.events.emit("sim_finished", f"{step.key}:finished", sim_id=step.key, kind=SIM_KIND.get(step.kind, step.kind),
                            duration_s=round(time.time() - j.started_epoch()), label=step.label, days=step.days,
                            leagues={k: {"days": r.days_simmed, "seconds": r.seconds}
                                     for k, r in results.items()})
            j.done("notified")
        if not j.is_done("published"):
            pid = svc.spawn_publish(self.cfg, f"site data after {step.key}") if self.cfg.publish else None
            j.done("published", pid=pid, skipped=not self.cfg.publish)
        if not self.cfg.keep_open_after_run or not svc.game.healthy():
            svc.game.close()
        backup.prune(self.cfg.backups_dir, self.cfg.backups_keep)


def run_daily(svc: Services, force: bool = False, require_kind: str | None = None,
              sleep=time.sleep, log=print) -> int:
    cfg, state = svc.config, RunnerState(svc.config.state_path)
    today = today_string(cfg)
    try:
        journal = Journal.load(cfg.journal_path)
    except JournalCorrupt as exc:
        svc.events.emit("sim_failed", sim_id=None, step="journal", resumable=False,
                        error=f"the run journal is unreadable ({exc}); "
                        "check the saves, then run: run.py repair --discard-journal")
        log(f"journal unreadable: {exc}")
        return EXIT_FATAL
    if journal is not None and journal.finished():
        journal.clear()
        journal = None
    if journal is not None:
        step = journal.step
        log(f"resuming interrupted run {journal.data['run_id']} ({step.key})")
        svc.events.emit("run_repaired", run_id=journal.data["run_id"], step=step.key)
        if require_kind and step.kind != require_kind:
            log(f"the interrupted run is {step.kind}, not {require_kind}")
    else:
        if not force and state.read().get("last_success_date") == today:
            log("already ran today; use `run.py now` to run again")
            return EXIT_OK
        try:
            step = svc.season.next_step(tuple(l.key for l in cfg.leagues))
        except Exception as exc:
            return _fail(svc, state, None, exc, today, log)
        if step is None:
            log("the calendar has nothing due")
            return EXIT_OK
        if require_kind and step.kind != require_kind:
            log(f"the calendar says {step.kind}, not {require_kind}; nothing was touched")
            return EXIT_FATAL
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        journal = Journal.create(cfg.journal_path, step, f"{stamp}-{step.key}")
        svc.events.emit("sim_started", f"{step.key}:started", sim_id=step.key, kind=SIM_KIND.get(step.kind, step.kind))
    for attempt in (1, 2):
        try:
            Execution(svc, journal, log).run()
        except NO_RETRY as exc:
            journal.fail(repr(exc))
            svc.game.close(force=True)
            return _fail(svc, state, journal, exc, today, log)
        except Exception as exc:
            journal.fail(repr(exc))
            log(f"attempt {attempt} failed: {exc!r}")
            svc.game.close(force=True)
            if attempt == 2:
                return _fail(svc, state, journal, exc, today, log)
            sleep(cfg.retry_wait_seconds)
            continue
        state.update(last_success_date=today, last_success_step=journal.data["step"]["key"],
                     last_success_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), last_failure=None)
        journal.clear()
        return EXIT_OK
    return EXIT_FAILED


def _fail(svc, state, journal, exc, today, log) -> int:
    key = journal.data["step"]["key"] if journal else None
    error = f"{type(exc).__name__}: {exc}"[:500]
    log(f"run failed: {error}")
    svc.events.emit("sim_failed", sim_id=key, step=_failed_stage(journal), error=error,
                    resumable=journal is not None, attempts=journal.data["attempts"] if journal else 0)
    state.update(last_failure={"date": today, "step": key, "error": error})
    return EXIT_FATAL if isinstance(exc, (Fatal, *NO_RETRY)) else EXIT_FAILED


def _failed_stage(journal) -> str:
    if journal is None:
        return "planning"
    for scope in [journal.data["run"], *journal.data["leagues"].values()]:
        for stage, entry in scope.items():
            if entry.get("state") == "started":
                return stage
    return "run"
