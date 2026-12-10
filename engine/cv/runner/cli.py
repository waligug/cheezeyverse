from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from .. import config as cfgmod
from . import adapters, backup, control, publish, remote
from .daily import EXIT_BUSY, EXIT_FATAL, EXIT_OK, run_daily
from .lock import SaveLock
from .notify import EventLog


def make_game(config, lock: SaveLock):
    if config.engine == "zengm":
        from ..zengm.game import ZenGMGame
        return ZenGMGame(config)
    from ..driver.game import Game
    return Game.for_windows(config.game_dir, config.leaguedata, lock.held)


def build_services(config, lock: SaveLock, strict: bool = True) -> adapters.Services:
    parts = adapters.resolve(config, strict)
    game = make_game(config, lock)
    return adapters.Services(config, parts["season"], parts["store"], parts["save_writer"],
                             parts["exporter"], EventLog(config.events_path), game,
                             publish.spawn_background, parts["guard"])


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", description="Cheezeyverse daily runner")
    sub = p.add_subparsers(dest="command", required=True)
    for name, text in (("daily", "the scheduled run: one sim step unless already done today"),
                       ("now", "run a sim step now, even if one already ran today"),
                       ("preseason", "sim the preseason in one go (refuses if the calendar disagrees)"),
                       ("status", "print runner state as JSON"), ("resume", "lift the pause"),
                       ("backup", "copy the three saves now"),
                       ("watch", "every minute: run `now` when the admin page asks, and the daily run once the Chicago clock passes 19:00"),
                       ("publish", "build the site and push it to gh-pages (normally spawned by a run)")):
        q = sub.add_parser(name, help=text)
        if name == "publish":
            q.add_argument("--message")
        if name == "watch":
            q.add_argument("--once", action="store_true")
            q.add_argument("--interval", type=float, default=60.0)
            q.add_argument("--log", help="append everything the watcher and its runs print to this file")
    sub.add_parser("pause", help="stop daily runs until resume").add_argument("reason", nargs="*")
    repair = sub.add_parser("repair", help="set aside an unreadable run journal")
    repair.add_argument("--discard-journal", action="store_true", required=True)
    rehearse = sub.add_parser("rehearse", help="test daily runs on save COPIES, steps read from each save's day")
    rehearse.add_argument("--sims", type=int, default=1)
    probe = sub.add_parser("probe", help="EXPERIMENTAL: inspect FBPB3 multi-day buttons on a save COPY")
    probe.add_argument("what", choices=["labels", "click"])
    probe.add_argument("--save", required=True)
    probe.add_argument("--target", default="sim_to_game")
    return p


def main(argv=None, config=None) -> int:
    args = _parser().parse_args(argv)
    config = config or cfgmod.load()
    handler = {"status": _status, "pause": _pause, "resume": _resume, "publish": _publish,
               "repair": _repair, "watch": _watch}.get(args.command)
    if handler:
        return handler(args, config)
    lock = SaveLock(config.lock_path)
    if not lock.acquire():
        print("another run holds the save lock", file=sys.stderr)
        return EXIT_BUSY
    try:
        if args.command == "backup":
            return _backup(config)
        if args.command == "probe":
            return _probe(args, config, lock)
        if args.command == "rehearse":
            return _rehearse(args, config, lock)
        if control.is_paused(config) and args.command == "daily":
            print("paused; `run.py resume` to lift")
            return EXIT_OK
        if args.command in ("daily", "now") and remote.paused(config):
            print("paused from the admin page (sims_paused); nothing was touched")
            return EXIT_OK
        try:
            svc = build_services(config, lock)
        except adapters.NotConfigured as exc:
            print(str(exc), file=sys.stderr)
            return EXIT_FATAL
        return run_daily(svc, force=args.command in ("now", "preseason"),
                         require_kind="preseason" if args.command == "preseason" else None)
    finally:
        lock.release()


def _watch(args, config) -> int:
    if args.log:
        Path(args.log).parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(args.log, "a", encoding="utf-8", buffering=1)
    return remote.watch(config, lambda: main(["now"], config), once=args.once, interval=args.interval,
                        daily=lambda: main(["daily"], config))


def _status(args, config) -> int:
    probe = SaveLock(config.lock_path)
    busy = not probe.acquire()
    if not busy:
        probe.release()
    print(json.dumps(control.status(config, busy), indent=1, default=str))
    return EXIT_OK


def _pause(args, config) -> int:
    control.pause(config, " ".join(args.reason))
    EventLog(config.events_path).emit("paused", reason=" ".join(args.reason))
    print("paused")
    return EXIT_OK


def _resume(args, config) -> int:
    control.resume(config)
    print("resumed")
    return EXIT_OK


def _publish(args, config) -> int:
    return publish.run_publisher(config, EventLog(config.events_path), args.message)


def _repair(args, config) -> int:
    path = config.journal_path
    if path.exists():
        aside = path.with_name(f"{path.name}.{time.strftime('%Y%m%d-%H%M%S')}.discarded")
        shutil.move(str(path), aside)
        print(f"moved the journal to {aside}")
    return EXIT_OK


def _backup(config) -> int:
    root = config.backups_dir / f"manual-{time.strftime('%Y%m%d-%H%M%S')}"
    done = {l.key: str(backup.backup_save(config.save_dir(l.key), root)) for l in config.leagues}
    backup.prune(config.backups_dir, config.backups_keep)
    EventLog(config.events_path).emit("backup_done", leagues=done)
    print(json.dumps(done, indent=1))
    return EXIT_OK


def _rehearse(args, config, lock, game=None) -> int:
    from . import rehearsal
    refused = rehearsal.refusal(config)
    if refused:
        print(refused, file=sys.stderr)
        return EXIT_FATAL
    if game is None:
        game = make_game(config, lock)
    return rehearsal.rehearse(rehearsal.services(config, game), args.sims)


def _probe(args, config, lock) -> int:
    live = {l.save_name for l in config.leagues}
    if args.save in live:
        print(f"{args.save} is a live league; probe on a COPY (see engine/SERVERPC.md)", file=sys.stderr)
        return EXIT_FATAL
    from ..driver import fast_paths
    from ..driver.game import Game
    game = Game.for_windows(config.game_dir, config.leaguedata, lock.held)
    try:
        game.load(args.save)
        if args.what == "labels":
            print(json.dumps(fast_paths.probe_labels(game.surface), indent=1))
        else:
            print(json.dumps(fast_paths.asdict_result(
                fast_paths.probe_click(game.surface, args.target)), indent=1))
    finally:
        game.close()
    return EXIT_OK
