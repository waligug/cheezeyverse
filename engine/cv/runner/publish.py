"""Publish web/data to gh-pages from a separate worktree, so the working tree is never touched.

The commit and push run in a detached background process (`run.py publish`): the push alone took
51 s in v1 and nothing else needs the machine by then. A failure writes a publish_failed event
for #ops instead of failing the sim, which is already saved and recorded."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..config import Config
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


def sync_data(source: Path, wt: Path) -> None:
    target = wt / "data"
    if target.exists():
        shutil.rmtree(target)
    # sample/ is dev fixtures; it never ships.
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("sample", ".*"))


def publish_now(config: Config, message: str | None = None) -> bool:
    """Returns True when something was pushed, False when there was nothing new."""
    if not config.web_data_dir.exists():
        raise PublishError(f"no data to publish at {config.web_data_dir}")
    wt = ensure_worktree(config)
    if _git(wt, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode == 0:
        _git(wt, "fetch", config.pages_remote, config.pages_branch, check=False)
        remote_ref = f"{config.pages_remote}/{config.pages_branch}"
        if _git(wt, "rev-parse", "--verify", "--quiet", remote_ref, check=False).returncode == 0:
            _git(wt, "reset", "--hard", remote_ref)
    sync_data(config.web_data_dir, wt)
    _git(wt, "add", "-A", "data")
    if not _git(wt, "status", "--porcelain").stdout.strip():
        return False
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    _git(wt, "commit", "-m", message or f"site data {stamp}")
    _git(wt, "push", config.pages_remote, f"HEAD:{config.pages_branch}")
    return True


def run_publisher(config: Config, events: EventLog, message: str | None = None) -> int:
    lock = SaveLock(config.data_dir / "publish.lock")
    if not lock.acquire():
        return 0
    try:
        for attempt in (1, 2):
            try:
                pushed = publish_now(config, message)
                events.emit("publish_done", pushed=pushed)
                return 0
            except Exception as exc:
                if attempt == 2:
                    events.emit("sim_failed", sim_id=None, step="publish", error=str(exc)[:500])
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
