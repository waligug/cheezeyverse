import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fakes  # noqa: E402
from cv.driver import saves, screens  # noqa: E402
from cv.driver.errors import DriverError, WrongLeague  # noqa: E402
from cv.driver.game import Game  # noqa: E402


def make_save(root: Path, name: str, serial: float | None, frac: float = 0.5, body=b"x" * 64):
    d = root / name
    d.mkdir(parents=True)
    (d / "league.dat").write_bytes(body)
    if serial is not None:
        (d / "saveinfo.dat").write_bytes(struct.pack("<2d", frac, serial))
    return d


def raises(exc, fn, *a):
    try:
        fn(*a)
    except exc as caught:
        return caught
    raise AssertionError(f"expected {exc.__name__}")


class SavingSurface(fakes.FakeSurface):
    def __init__(self, root, name, touch=(), write=True):
        super().__init__()
        self.root, self.name, self.touch, self.write = root, name, touch, write

    def click(self, point, wait=0.0):
        super().click(point, wait)
        if tuple(point) == tuple(screens.SAVE_NAME_OK):
            for n in ([self.name] if self.write else []) + list(self.touch):
                p = self.root / n / "league.dat"
                p.write_bytes(p.read_bytes() + b"y")
                os.utime(p, (p.stat().st_atime, p.stat().st_mtime + 5))

    def dismiss_all(self):
        pass

    def runtime_error(self):
        return None


def main():
    fakes.install_clock()
    root = Path(tempfile.mkdtemp())
    make_save(root, "CV_Prep", 46000.0)
    make_save(root, "CV_College", 46001.0)
    make_save(root, "CV_Pro", 46002.0)
    assert saves.save_rows(root) == ["CV_Pro", "CV_College", "CV_Prep"], "newest save first"
    assert saves.row_for(root, "CV_Prep") == 2

    make_save(root, "CV_Copy", 46000.0)
    assert set(saves.ambiguous_saves(root)) == {"CV_Prep", "CV_Copy"}
    raises(DriverError, saves.row_for, root, "CV_Prep")
    assert saves.row_for(root, "CV_Pro") == 0, "a tie elsewhere must not block a third save"

    make_save(root, "CV_Broken", None)
    assert "CV_Broken" in saves.ambiguous_saves(root)
    assert saves.save_rows(root)[-1] == "CV_Broken"
    raises(DriverError, saves.row_for, root, "CV_Nope")

    many = Path(tempfile.mkdtemp())
    for i in range(14):
        make_save(many, f"S{i:02d}", 40000.0 + i)
    raises(DriverError, saves.row_for, many, "S00")

    work = Path(tempfile.mkdtemp())
    for i, n in enumerate(("CV_Prep", "CV_College", "CV_Pro")):
        make_save(work, n, 46000.0 + i)
    game = Game(SavingSurface(work, "CV_Prep"), work, lambda: True, log=lambda *_: None)
    game.active = "CV_Prep"
    assert game.save() == work / "CV_Prep" / "league.dat"

    game = Game(SavingSurface(work, "CV_Prep", write=False), work, lambda: True, log=lambda *_: None)
    game.active = "CV_Prep"
    raises(DriverError, game.save)

    game = Game(SavingSurface(work, "CV_Prep", touch=("CV_Pro",)), work, lambda: True, log=lambda *_: None)
    game.active = "CV_Prep"
    err = raises(WrongLeague, game.save)
    assert "CV_Pro" in str(err)
    print("ok test_driver_saves")


if __name__ == "__main__":
    main()
