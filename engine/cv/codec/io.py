import shutil
import time
from datetime import datetime
from pathlib import Path

from .errors import CodecError

REPLACE_ATTEMPTS = 10


def backup_save(path, backup_dir):
    # named after the save's folder: every league's file is called league.dat
    who = path.parent.name or "unknown"
    dest = Path(backup_dir) / f'{datetime.now().strftime("%Y%m%d-%H%M%S")}-{who}'
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest / path.name)
    return dest


def verify_written(league, written):
    if len(written.players) != len(league.players):
        raise CodecError("record count changed after write")
    if len(written.data) != len(league.data):
        raise CodecError("written size differs from buffer")
    for a, b in zip(league.players, written.players):
        if (a.S, a.R, a.id) != (b.S, b.R, b.id) or a.values != b.values:
            raise CodecError(f"verification failed for {a.name}")
        if a.contract != b.contract:
            raise CodecError(f"contract verification failed for {a.name}: wrote {a.contract}, read back {b.contract}")
    written.teams()  # rosters, lineups and depth charts must agree with every player's team field


def replace_with_retry(tmp, target, sleep=time.sleep):
    # a virus scanner or indexer opening the fresh file makes the replace fail with WinError 5
    delay = 0.2
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            tmp.replace(target)
            return
        except PermissionError as exc:
            print(f"league.dat is locked ({exc.__class__.__name__}), retrying "
                  f"{attempt + 1}/{REPLACE_ATTEMPTS} in {delay:.1f}s: {target.parent.name}", flush=True)
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            sleep(delay)
            delay = min(delay * 2, 1.0)


def save_league(league, backup_dir=None):
    """Write in place after a fresh parse of the temp file agrees with every value in memory."""
    from .league import LeagueDat
    if league.path is None:
        raise CodecError("league has no path to save to")
    if backup_dir:
        backup_save(league.path, backup_dir)
    tmp = league.path.with_suffix(".dat.tmp")
    tmp.write_bytes(league.data)
    try:
        verify_written(league, LeagueDat.open(tmp))
    except CodecError:
        tmp.unlink()
        raise
    replace_with_retry(tmp, league.path)


def load_league(path):
    from .league import LeagueDat
    return LeagueDat.open(path)
