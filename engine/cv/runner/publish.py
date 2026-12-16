"""Builds the whole site and pushes it to gh-pages; archive/ (the v1 site) is never touched."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

from ..config import Config, read_dotenv
from .lock import SaveLock
from .notify import EventLog


class PublishError(RuntimeError):
    pass


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise PublishError(f"git {' '.join(args)}: {(result.stderr or result.stdout).strip()[:400]}")
    return result


def ensure_worktree(config: Config) -> Path:
    wt, repo = config.pages_worktree, config.repo
    if (wt / ".git").exists():
        return wt
    wt.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, "fetch", config.pages_remote, config.pages_branch, check=False)
    remote_ref = f"{config.pages_remote}/{config.pages_branch}"
    has_remote = _git(repo, "rev-parse", "--verify", "--quiet", remote_ref, check=False).returncode == 0
    if has_remote:
        _git(repo, "worktree", "add", "-f", "-B", config.pages_branch, str(wt), remote_ref)
    else:
        _git(repo, "worktree", "add", "--orphan", "-b", config.pages_branch, str(wt))
    return wt


KEEP = {".git", "archive", "CNAME"}


def build_site(config: Config) -> Path:
    script = config.repo / "tools" / "v2" / "build_site.py"
    module = types.ModuleType("cv_build_site")
    module.__file__ = str(script)
    exec(compile(script.read_text(encoding="utf-8"), str(script), "exec"), module.__dict__)
    env = {**read_dotenv(config.repo / ".env"), **os.environ}
    return module.build(config.data_dir / "site", root=config.repo, data_dir=config.web_data_dir, env=env,
                        log=lambda *_: None)


def sync_site(built: Path, wt: Path) -> None:
    for item in wt.iterdir():
        if item.name in KEEP:
            continue
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
    shutil.copytree(built, wt, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*KEEP))
    (wt / ".nojekyll").write_text("")


def publish_now(config: Config, message: str | None = None) -> bool:
    """Returns True when something was pushed, False when there was nothing new."""
    if not (config.web_data_dir / "universe.json").exists():
        raise PublishError(f"no site data to publish at {config.web_data_dir}")
    wt = ensure_worktree(config)
    if _git(wt, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode == 0:
        _git(wt, "fetch", config.pages_remote, config.pages_branch, check=False)
        remote_ref = f"{config.pages_remote}/{config.pages_branch}"
        if _git(wt, "rev-parse", "--verify", "--quiet", remote_ref, check=False).returncode == 0:
            _git(wt, "reset", "--hard", remote_ref)
    sync_site(build_site(config), wt)
    _git(wt, "add", "-A")
    if not _git(wt, "status", "--porcelain").stdout.strip():
        return False
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    _git(wt, "commit", "-m", message or f"site {stamp}")
    _git(wt, "push", config.pages_remote, f"HEAD:{config.pages_branch}")
    return True


def run_publisher(config: Config, events: EventLog, message: str | None = None) -> int:
    lock = SaveLock(config.data_dir / "publish.lock")
    if not lock.acquire():  # every event names the message it was started with, so a waiter knows its own
        events.emit("publish_busy", message=message)
        return 3  # busy: another publisher holds the lock and nothing was published by this one
    try:
        for attempt in (1, 2):
            try:
                pushed = publish_now(config, message)
                events.emit("publish_done", pushed=pushed, message=message)
                return 0
            except Exception as exc:
                if attempt == 2:
                    events.emit("sim_failed", sim_id=None, step="publish", error=str(exc)[:500], message=message)
                    return 1
    finally:
        lock.release()
    return 1


def spawn_background(config: Config, message: str | None = None) -> int | None:
    run_py = config.repo / "engine" / "run.py"
    log = config.data_dir / "publish.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, str(run_py), "publish"] + (["--message", message] if message else [])
    flags = {}
    if os.name == "nt":
        flags["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        flags["start_new_session"] = True
    with log.open("ab") as stream:
        proc = subprocess.Popen(args, stdout=stream, stderr=stream, stdin=subprocess.DEVNULL, **flags)
    return proc.pid
