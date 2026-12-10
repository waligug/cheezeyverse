"""The admin page's switches in cv2_settings: sims_paused stops runs, run_now_requested asks for one."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from .control import RunnerState, is_paused, run_is_due, today_string

EXIT_BUSY = 3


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
    return _truthy(settings(config, gateway).get("sims_paused"))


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
    """Start today's run once the Chicago clock passes run_hour. One attempt per Chicago day: a failed run
    raises its own alert and the journal waits for `run.py daily`, it is not retried every minute."""
    if is_paused(config) or not run_is_due(config, now):
        return False
    state, today = RunnerState(config.state_path), today_string(config, now)
    if state.read().get("watch_attempt_date") == today:
        return False
    state.update(watch_attempt_date=today)
    log(f"daily run due ({config.run_hour}:00 {config.timezone})")
    code = daily()
    if code == EXIT_BUSY:
        state.update(watch_attempt_date=None)
    return code == 0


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
