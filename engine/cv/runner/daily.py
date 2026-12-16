"""The daily run as a resumable state machine: every stage checks the journal first."""
from __future__ import annotations

import json
import secrets
import time
from datetime import datetime, timedelta, timezone

from ..driver.errors import SeasonBoundary, WrongLeague
from ..driver.saves import file_mark
from ..season.progression import unplaced
from ..store.gateway import ClaimRefused, NotDue
from . import backup
from .adapters import NotConfigured, Services
from .control import RunnerState, local_now, today_string
from .journal import Journal, JournalCorrupt, league_plan
from .protocols import ApplyResult, LeagueResult

SIM_KIND = {"playoffs": "playoff"}
EXIT_OK, EXIT_FAILED, EXIT_FATAL, EXIT_BUSY, EXIT_UNPUBLISHED, EXIT_NOT_DUE = 0, 1, 2, 3, 4, 5
EXIT_OLD_JOURNAL = 6  # an interrupted run from the old build: never resumed until the owner marks it reconciled
JOURNAL_BUILD = 2
DUE_EARLY_SECONDS = 300  # a nightly that fires up to this long before the sim's time still runs
NO_RETRY = (NotConfigured, SeasonBoundary, WrongLeague, JournalCorrupt, ClaimRefused)
PUBLISH_WAIT_SECONDS = 300
PREPARE_WAITS = (5, 20, 60)  # a failed read before the claim is tried again after these waits, then alerted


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
            if self.cfg.publish:
                since, tag = _log_size(svc.events), f"site data after {step.key} (run {j.data['run_id']})"
                pid = svc.spawn_publish(self.cfg, tag)
                j.done("published", pid=pid, skipped=False, tag=tag, **wait_for_publish(svc.events, since, tag))
            else:
                j.done("published", pid=None, skipped=True)
        if not self.cfg.keep_open_after_run or not svc.game.healthy():
            svc.game.close()
        backup.prune(self.cfg.backups_dir, self.cfg.backups_keep)


def run_daily(svc: Services, force: bool = False, require_kind: str | None = None,
              sleep=time.sleep, log=print, sim: str | None = None) -> int:
    try:
        return _run(svc, force, require_kind, sleep, log, sim)
    finally:
        try:
            _ask(svc, "mark_disk", None)
        except Exception as exc:
            log(f"could not read the saved universe after the run: {exc!r}")


def _run(svc, force, require_kind, sleep, log, sim) -> int:
    """sim names the step a deliberate run is for (for example s2030-regular-3); anything else is refused.
    Everything before the claim (state, due time, plan) is read inside the handled path: a failed read is retried,
    then alerted, and recorded as not claimed so the watcher may try again."""
    cfg, state = svc.config, RunnerState(svc.config.state_path)
    today = today_string(cfg)
    carried = []  # a failure reported while acknowledging an earlier run, kept through the chained run's result
    for wait in PREPARE_WAITS + (None,):
        try:
            ready = _prepare(svc, state, today, force, require_kind, log, sim, carried)
            break
        except Exception as exc:
            if wait is None or isinstance(exc, (Fatal, *NO_RETRY)):
                return _fail(svc, state, None, exc, today, log)
            log(f"before the claim: {exc!r}; trying again in {wait} s")
            sleep(wait)
            _from_disk(svc)
    if isinstance(ready, int):
        return carried[-1] if ready == EXIT_OK and carried else ready
    journal, resumed = ready
    gateway = getattr(getattr(svc.season, "hub", None), "gateway", None)
    if hasattr(gateway, "claim_as"):  # a running row is ours only when this run claimed it; only `now --sim` may be early
        gateway.claim_as(journal.data["run_id"], force=bool(sim))
    for attempt in (1, 2):
        try:
            Execution(svc, journal, log).run()
        except NotDue as exc:
            journal.fail(repr(exc))
            svc.game.close(force=True)
            _from_disk(svc)
            log(f"not due: the database refused the claim ({exc}); nothing was claimed, the run resumes when due")
            return EXIT_NOT_DUE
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
            _from_disk(svc)  # the retry works from what was saved, not from what the failed attempt held
            try:  # and from a claim checked exactly as a restart checks it
                _verify(svc, journal)
            except ClaimRefused as exc:
                return _fail(svc, state, journal, exc, today, log)
            continue
        try:  # a finish accepted on read-back passes the same claim checks as a restart before it counts
            _verify(svc, journal)
        except ClaimRefused as exc:
            return _fail(svc, state, journal, exc, today, log)
        code = _report_publish(svc, state, journal, log)  # reported before the success is recorded
        _succeeded(state, journal, _run_date(cfg, journal))
        journal.clear()
        if resumed and not force and sim is None and _run_date(cfg, journal) != today:
            log("the resumed run was for an earlier night; now tonight's sim, if it is due")
            after = run_daily(svc, force, require_kind, sleep, log, sim)
            if code != EXIT_OK and after != EXIT_OK:
                log(f"note: the recovered run's site was NOT published (exit {code}); `run.py status` shows last_publish, "
                    "then run: python engine/run.py publish")
            return after if after != EXIT_OK or code == EXIT_OK else code
        return carried[-1] if code == EXIT_OK and carried else code
    return EXIT_FAILED


def _prepare(svc, state, today, force, require_kind, log, sim, carried):
    """An exit code, or (journal, resumed) ready to run. Raises on a failed read; changes nothing it refuses."""
    cfg = svc.config
    if _ask(svc, "check_disk", False):
        log("this process held an old universe that another run has moved on; working from the saved one")
    try:
        journal = Journal.load(cfg.journal_path)
    except JournalCorrupt as exc:
        svc.events.emit("sim_failed", sim_id=None, step="journal", resumable=False,
                        error=f"the run journal is unreadable ({exc}); "
                        "check the saves, then run: run.py repair --discard-journal")
        log(f"journal unreadable: {exc}")
        return EXIT_FATAL
    if journal is not None and not journal.finished() and not _ours(journal):
        log(f"the interrupted run {journal.data['run_id']} ({journal.data['step']['key']}) was written by the old build "
            "and is not resumed automatically. Check the sim rows, the player rows and the saves, then run: "
            "run.py journal --reconciled")
        return EXIT_OLD_JOURNAL
    if journal is not None and sim and not journal.finished() and journal.step.key != sim:
        log(f"the interrupted run is {journal.step.key}, not {sim}; nothing was touched")
        return EXIT_FATAL
    if journal is not None and journal.finished():
        key = journal.data["step"]["key"]
        if not _acknowledged(state.read(), journal):
            code = _report_publish(svc, state, journal, log)
            _succeeded(state, journal, _run_date(cfg, journal))
            log(f"run {journal.data['run_id']} ({key}) had finished; recorded its success")
            tonight = _run_date(cfg, journal) == today
            waiting = sim is None and not force and not tonight and _not_due(svc, state, log)[0]
            chain = sim not in (None, key) or (sim is None and not force and not tonight and not waiting)
            if not chain:  # acknowledging is not permission to start another sim
                journal.clear()
                return EXIT_NOT_DUE if waiting and code == EXIT_OK else code
            if code != EXIT_OK:
                carried.append(code)
        journal.clear()
        journal = None
    if journal is not None:
        step = journal.step
        log(f"resuming interrupted run {journal.data['run_id']} ({step.key})")
        svc.events.emit("run_repaired", run_id=journal.data["run_id"], step=step.key)
        if require_kind and step.kind != require_kind:
            log(f"the interrupted run is {step.kind}, not {require_kind}")
        claimed = getattr(svc.season, "claimed", None)
        if claimed is not None and not claimed(step.key):  # never claimed yet: due and preflight exactly as a fresh run
            if _not_due(svc, state, log, refuse=not force)[0]:
                return EXIT_NOT_DUE
            _preflight(svc, step)
        else:  # reconciled or not: a recorded claim is checked like a fresh one
            _verify(svc, journal)
        return journal, True
    if not force and state.read().get("last_success_date") == today:
        log("already ran today; use `run.py now` to run again")
        return EXIT_OK
    waiting, at = _not_due(svc, state, log, refuse=not force)
    if waiting:
        return EXIT_NOT_DUE
    step = svc.season.next_step(tuple(l.key for l in cfg.leagues))
    refused = None
    if step is None:
        log("the calendar has nothing due")
        refused = EXIT_OK
    elif require_kind and step.kind != require_kind:
        log(f"the calendar says {step.kind}, not {require_kind}; nothing was touched")
        refused = EXIT_FATAL
    elif sim and step.key != sim:
        log(f"the calendar says {step.key}, not {sim}; nothing was touched")
        refused = EXIT_FATAL
    if refused is not None:
        _from_disk(svc)  # the plan lived only in memory: nothing of it is saved
        return refused
    try:
        _preflight(svc, step)
    except Fatal:
        _from_disk(svc)
        raise
    _ask(svc, "commit_plan", None)
    stamp = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{secrets.token_hex(4)}"  # unique even within one second
    night = today_string(cfg, at) if at is not None and today_string(cfg, at) < today else today
    journal = Journal.create(cfg.journal_path, step, f"{stamp}-{step.key}", run_date=night)  # a late run keeps its night
    svc.events.emit("sim_started", f"{step.key}:started", sim_id=step.key, kind=SIM_KIND.get(step.kind, step.kind))
    return journal, False


def _ask(svc, name, default):
    fn = getattr(svc.season, name, None)
    return fn() if fn else default


def _not_due(svc, state, log, refuse=True):
    """(refused, at). Refused (logged, and noted for the watcher) while the scheduled row the claim would take is more
    than DUE_EARLY_SECONDS away. A row with no time is due. at is that row's time as the database has it now."""
    at, now = _ask(svc, "next_sim_at", (None, None))
    try:
        due = not refuse or at is None or now >= at - timedelta(seconds=DUE_EARLY_SECONDS)
    except TypeError:
        due = True
    if due:
        if refuse and state.read().get("not_due_until"):
            state.update(not_due_until=None, not_due_seen=None)
        return False, at
    local = local_now(svc.config, at)
    state.update(not_due_until=at.isoformat(), not_due_seen=now.isoformat())
    log(f"not due until {local:%H:%M} ({local:%Y-%m-%d} {svc.config.timezone}); the next sim is scheduled then, "
        "so nothing was run; only `python engine/run.py now --sim <key>` claims it early")
    return True, at


def _run_date(cfg, journal) -> str:
    """The local night the run was for; a journal from before run_date existed uses the night it started."""
    return journal.data.get("run_date") or today_string(cfg, datetime.fromisoformat(journal.data["started_at"]))


def _log_size(events) -> int:
    try:
        return events.path.stat().st_size
    except OSError:
        return 0


def wait_for_publish(events, since: int, tag: str | None = None) -> dict:
    """Waits for the publisher's own word (publish_done, publish_busy, or its publish failure) after byte offset since.
    With a tag, only events carrying that tag as their message count."""
    deadline = time.monotonic() + PUBLISH_WAIT_SECONDS
    while True:
        try:
            with events.path.open("rb") as stream:
                stream.seek(since)
                lines = stream.read().decode("utf-8", "replace").splitlines()
        except OSError:
            lines = []
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            payload = event.get("payload") or {}
            if tag and payload.get("message") != tag:
                continue
            if event.get("type") == "publish_done":
                return {"ok": True}
            if event.get("type") == "publish_busy":
                return {"ok": False, "error": "another publisher held the lock, so this run's data was not published"}
            if event.get("type") == "sim_failed" and payload.get("step") == "publish":
                return {"ok": False, "alerted": True, "error": str(payload.get("error") or "publisher failed")}
        if time.monotonic() >= deadline:
            return {"ok": False, "error": f"no word from the publisher within {PUBLISH_WAIT_SECONDS} s"}
        time.sleep(2)


def _report_publish(svc, state, journal, log) -> int:
    info, key = journal.info("published"), journal.data["step"]["key"]
    ok = None if info.get("skipped") else info.get("ok", None)
    state.update(last_publish={"run": journal.data["run_id"], "step": key, "ok": ok, "error": info.get("error")})
    if ok is not False:
        return EXIT_OK
    error = f"the sim finished but the site was NOT published ({info.get('error')}); " \
            f"see {svc.config.data_dir / 'publish.log'}, then run: run.py publish"
    log(error)
    if not info.get("alerted"):
        svc.events.emit("sim_failed", f"{journal.data['run_id']}:publish", sim_id=key, step="publish", resumable=False,
                        error=error)
    return EXIT_UNPUBLISHED


def _from_disk(svc) -> None:
    """After a failure: what the engine holds in memory may be ahead of what was saved, so nothing may trust it."""
    reload = getattr(svc.season, "reload", None)
    if reload:
        reload()


def _acknowledged(state: dict, journal) -> bool:
    if state.get("last_success_run"):
        return state["last_success_run"] == journal.data["run_id"]
    return state.get("last_success_step") == journal.data["step"]["key"]


def _succeeded(state, journal, date) -> None:
    state.update(last_success_date=date, last_success_step=journal.data["step"]["key"],
                 last_success_run=journal.data["run_id"],
                 last_success_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), last_failure=None,
                 not_due_until=None, not_due_seen=None)


def _fail(svc, state, journal, exc, today, log) -> int:
    _from_disk(svc)  # a later run in this process (the watcher) starts from disk
    key = journal.data["step"]["key"] if journal else None
    error = f"{type(exc).__name__}: {exc}"[:500]
    log(f"run failed: {error}")
    fatal = isinstance(exc, (Fatal, *NO_RETRY))
    svc.events.emit("sim_failed", None if journal else f"planning:{today}", sim_id=key, step=_failed_stage(journal),
                    error=error, resumable=journal is not None, attempts=journal.data["attempts"] if journal else 0)
    state.update(last_failure={"date": today, "step": key, "error": error, "claimed": _claimed(svc, journal)})
    return EXIT_FATAL if fatal else EXIT_FAILED


def _preflight(svc, step) -> None:
    """Before any claim, fresh or resumed: what the offseason would stop on after the claim (seats, Summer refusals)."""
    if step.kind != "offseason":
        return
    hub = getattr(svc.season, "hub", None)
    problems = unplaced(hub.uni, getattr(svc.season, "progress", None)) if hub is not None else []
    problems += _ask(svc, "summer_preflight", [])  # the same refusal settlement would raise, before the night locks
    if problems:
        raise Fatal("; ".join(problems) + "; nothing was claimed")


def _verify(svc, journal) -> None:
    """A claim this engine recorded is trusted only after the same checks a restart makes."""
    claimed, verify = getattr(svc.season, "claimed", None), getattr(svc.season, "verify_claim", None)
    if verify is not None and (claimed is None or claimed(journal.step.key)):
        verify(journal.step.key, journal.data["run_id"])


def _ours(journal) -> bool:
    """Written by this build (or marked reconciled by the owner): the old build's journals carry neither."""
    return journal.data.get("build") == JOURNAL_BUILD or bool(journal.data.get("reconciled"))


def _claimed(svc, journal) -> bool:
    """Whether the failed run had really claimed its sim (the watcher may try again when it had not)."""
    if journal is None:
        return False
    try:
        claimed = getattr(svc.season, "claimed", None)
        return claimed(journal.step.key) if claimed else True
    except Exception:
        return True


def _failed_stage(journal) -> str:
    if journal is None:
        return "planning"
    for scope in [journal.data["run"], *journal.data["leagues"].values()]:
        for stage, entry in scope.items():
            if entry.get("state") == "started":
                return stage
    return "run"
