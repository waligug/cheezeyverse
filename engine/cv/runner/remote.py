"""The admin page's switches in cv2_settings: sims_paused stops runs, run_now_requested asks for one."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from .control import RunnerState, is_paused, run_is_due, today_string

EXIT_OK, EXIT_FAILED, EXIT_BUSY, EXIT_UNPUBLISHED, EXIT_NOT_DUE = 0, 1, 3, 4, 5
EARLY = timedelta(seconds=300)  # daily.DUE_EARLY_SECONDS
RECHECK = timedelta(minutes=10)  # a saved "not due until" is checked against the database at least this often
UNCLAIMED_TRIES = 3  # failures before any claim that may each be tried again the same night


def _gateway(config):
    from ..adapters.hub import get_hub
    return get_hub(config).gateway


def _truthy(value) -> bool:
    if isinstance(value, dict):
        value = value.get("paused", value.get("requested", value.get("at")))
    return bool(value) and value != "false"


def settings(config, gateway=None) -> dict:
    try:
        return (gateway or _gateway(config)).settings()
    except Exception:
        return {}


def paused(config, gateway=None) -> bool:
    """Fails closed: when the admin settings cannot be read, this try counts as paused."""
    try:
        flags = (gateway or _gateway(config)).settings()
    except Exception:
        return True
    return _truthy(flags.get("sims_paused"))


def requested_at(value):
    if isinstance(value, dict):
        value = value.get("at", value.get("requested"))
    if isinstance(value, str):
        try:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        except ValueError:
            return datetime.now(timezone.utc)
    return datetime.now(timezone.utc) if value else None


def tick(config, run, gateway=None, log=print) -> bool:
    if is_paused(config):
        return False
    gateway = gateway or _gateway(config)
    flags = gateway.settings()
    asked = requested_at(flags.get("run_now_requested"))
    if asked is None or _truthy(flags.get("sims_paused")):
        return False
    last = RunnerState(config.state_path).read().get("last_success_at")
    if last and datetime.fromisoformat(last) >= asked:
        gateway.set_setting("run_now_requested", False)
        return False
    log("run requested from the admin page")
    try:
        code = run()
    except Exception:
        gateway.set_setting("run_now_requested", False)
        raise
    if code == EXIT_BUSY:
        log("another run holds the saves; the request stays open")
        return False
    gateway.set_setting("run_now_requested", False)
    return True


def daily_tick(config, daily, now=None, log=print) -> bool:
    """Start today's run once the Chicago clock passes run_hour. One attempt per Chicago day: a run that claimed a sim
    and failed raises its own alert and the journal waits for `run.py daily`, it is not retried every minute. Not an
    attempt (tried again next minute): busy, not due yet, a failure before any claim, or a run that only finished an
    earlier night's sim."""
    if is_paused(config) or not run_is_due(config, now):
        return False
    state, today = RunnerState(config.state_path), today_string(config, now)
    seen = state.read()
    stalled = seen.get("watch_attempt_open") and not config.journal_path.exists()  # stopped before any outcome or claim
    if (seen.get("watch_attempt_date") == today and not stalled) or _waiting(seen, now):
        return False
    state.update(watch_attempt_date=today, watch_attempt_open=True)
    log(f"daily run due ({config.run_hour}:00 {config.timezone})")
    try:
        code = daily()
    except Exception:
        state.update(watch_attempt_date=None, watch_attempt_open=None)
        raise
    state.update(watch_attempt_open=None)  # the attempt has an outcome
    after = state.read()
    early = code in (EXIT_OK, EXIT_UNPUBLISHED) and after.get("last_success_date") != today \
        and after.get("last_success_run") != seen.get("last_success_run")
    unclaimed = code == EXIT_FAILED and (after.get("last_failure") or {}).get("claimed") is False
    if unclaimed:  # tried again, but only a few times a night: a lasting outage is alerted, not hammered
        tries = ((after.get("watch_unclaimed") or {}).get(today) or 0) + 1
        state.update(watch_unclaimed={today: tries})
        unclaimed = tries < UNCLAIMED_TRIES
        if not unclaimed:
            log(f"the run failed before any claim {tries} times tonight; not trying again until `run.py daily`")
    if code in (EXIT_BUSY, EXIT_NOT_DUE) or early or unclaimed:
        state.update(watch_attempt_date=None)
    return code == 0


def _waiting(seen, now=None) -> bool:
    """True while a refused run's sim is still more than the early tolerance away, for at most RECHECK since the
    refusal: after that the run reads the database's time again (it may have moved, or been cleared)."""
    try:
        now = now or datetime.now(timezone.utc)
        until, checked = seen.get("not_due_until"), seen.get("not_due_seen")
        return bool(until and checked) and now < datetime.fromisoformat(until) - EARLY \
            and now < datetime.fromisoformat(checked) + RECHECK
    except (TypeError, ValueError):
        return False


def watch(config, run, once=False, interval=60.0, sleep=time.sleep, gateway=None, log=print, daily=None, now=None) -> int:
    while True:
        try:
            tick(config, run, gateway, log)
        except Exception as exc:
            log(f"watch: {exc!r}")
        if daily is not None:
            try:
                daily_tick(config, daily, now() if now else None, log)
            except Exception as exc:
                log(f"watch daily: {exc!r}")
        if once:
            return 0
        sleep(interval)
