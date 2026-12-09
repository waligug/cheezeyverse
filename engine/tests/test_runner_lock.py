import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402,F401
from cv.runner.lock import LockBusy, SaveLock  # noqa: E402

ENGINE = str(Path(__file__).resolve().parents[1])


def main():
    path = Path(tempfile.mkdtemp()) / "lock"
    a, b = SaveLock(path), SaveLock(path)
    assert a.acquire() and a.held()
    assert not a.acquire(), "the same object cannot take it twice"
    assert not b.acquire(), "a second holder is refused, never queued"
    try:
        with b:
            raise AssertionError
    except LockBusy:
        pass
    child = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {ENGINE!r})
        from cv.runner.lock import SaveLock
        sys.exit(0 if SaveLock({str(path)!r}).acquire() else 7)""")
    assert subprocess.run([sys.executable, "-c", child]).returncode == 7, "another process is refused too"
    a.release()
    assert not a.held()
    assert subprocess.run([sys.executable, "-c", child]).returncode == 0, "released on exit and on release"
    assert b.acquire()
    b.release()
    try:
        b.release()
        raise AssertionError
    except RuntimeError:
        pass
    print("ok test_runner_lock")


if __name__ == "__main__":
    main()
