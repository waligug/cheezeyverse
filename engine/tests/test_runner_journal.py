import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402,F401
from cv.runner.journal import Journal, JournalCorrupt, league_plan  # noqa: E402
from cv.runner.protocols import Step  # noqa: E402

STEP = Step("s1-regular-01", "regular", 14, ("prep",), {"prep": 30}, "x")
MARK = (100.0, 64)


def fresh():
    return Journal.create(Path(tempfile.mkdtemp()) / "j.json", STEP, "run1")


def plan(j, current=MARK, prepared=MARK):
    return league_plan(j, "prep", current, prepared)


def main():
    j = fresh()
    assert plan(j) == "fresh"
    j.done("backup", "prep")
    assert plan(j) == "fresh", "a backup alone changes nothing on disk"
    j.begin("apply", "prep", ids=["a"])
    assert plan(j) == "reapply", "an apply cut short is undone from the pre-run backup"
    j.done("apply", "prep", ids=["a"])
    assert plan(j) == "fresh", "apply proven and marked in the store: only the prepared copy is redone"
    j.done("prepared", "prep", mark=list(MARK), path="x")
    assert plan(j) == "sim"
    assert plan(j, current=(101.0, 64)) == "restore_and_sim", "file changed since apply"
    j.begin("sim", "prep")
    assert plan(j) == "sim", "an unsaved sim is simply run again"
    j.begin("save", "prep")
    assert plan(j) == "restore_and_sim", "a save in flight leaves league.dat unreliable"
    j.done("save", "prep", days=14)
    assert plan(j, current=(999.0, 1)) == "record_only", "never re-sim a saved league"
    j.done("record", "prep")
    assert plan(j) == "skip"

    reloaded = Journal.load(j.path)
    assert reloaded.step == STEP and reloaded.is_done("record", "prep")
    assert reloaded.info("apply", "prep")["ids"] == ["a"]
    reloaded.reset("save", league="prep")
    assert Journal.load(j.path).state("save", "prep") is None
    assert not j.finished()
    for stage in ("exported", "season_recorded", "notified", "published"):
        j.done(stage)
    assert Journal.load(j.path).finished()
    j.clear()
    assert Journal.load(j.path) is None, "a missing journal is clean"

    j.path.write_text("{oops")
    try:
        Journal.load(j.path)
        raise AssertionError("an unreadable journal must never read as clean")
    except JournalCorrupt:
        pass
    j.path.write_text('{"nope": 1}')
    try:
        Journal.load(j.path)
        raise AssertionError
    except JournalCorrupt:
        pass
    print("ok test_runner_journal")


if __name__ == "__main__":
    main()
