from __future__ import annotations

import shutil
from pathlib import Path

SKIP = {"html", "pbp"}
SKIP_SUFFIX = {".mdb", ".ldb"}


def _ignore(_directory, names):
    return [n for n in names if n in SKIP or Path(n).suffix.lower() in SKIP_SUFFIX]


def backup_save(save_dir: Path, dest_root: Path) -> Path:
    """Whole save folder minus the regenerable HTML export and Access exports."""
    dest = Path(dest_root) / Path(save_dir).name
    if dest.exists():
        shutil.rmtree(dest)
    Path(save_dir).mkdir(parents=True, exist_ok=True)
    shutil.copytree(save_dir, dest, ignore=_ignore)
    return dest


def snapshot_prepared(save_dir: Path, dest_root: Path) -> Path:
    """Only what a sim changes: league.dat and saveinfo.dat (world.json for ZenGM), as they stand after changes were applied."""
    dest = Path(dest_root) / Path(save_dir).name
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("league.dat", "saveinfo.dat", "world.json"):
        source = Path(save_dir) / name
        if source.exists():
            shutil.copy2(source, dest / name)
    return dest


def restore(backup_dir: Path, save_dir: Path) -> None:
    """Copy a backup back over the live save. The game must be closed. saveinfo.dat travels with it,
    so the Load list order is what it was."""
    for source in Path(backup_dir).rglob("*"):
        if source.is_file():
            target = Path(save_dir) / source.relative_to(backup_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def prune(backups_dir: Path, keep: int) -> list[Path]:
    """Drop all but the newest `keep` run folders (names sort by time)."""
    runs = sorted(p for p in Path(backups_dir).glob("*") if p.is_dir())
    old = runs[:-keep] if keep > 0 else runs
    for path in old:
        shutil.rmtree(path, ignore_errors=True)
    return old
