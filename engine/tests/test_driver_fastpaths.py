import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fakes  # noqa: E402
from cv import config as cfgmod  # noqa: E402
from cv.driver import fast_paths, ocr  # noqa: E402
from cv.runner import adapters  # noqa: E402


def raises(exc, fn, *a):
    try:
        fn(*a)
    except exc as caught:
        return caught
    raise AssertionError(f"expected {exc.__name__}")


def main():
    fakes.install_clock()
    cfg = cfgmod.load(env={"CV_SEASON": "off", "CV_STORE": "off", "CV_SAVE_WRITER": "off", "CV_EXPORTER": "off"}, dotenv=None)
    assert cfg.fast_paths is False, "fast paths are off by default"
    assert cfgmod.load(env={"CV_FAST_PATHS": "1"}, dotenv=None).fast_paths is True

    record = Path(tempfile.mkdtemp()) / "fp.json"
    off = fast_paths.MultiDayButtons(False, record)
    assert "disabled" in str(raises(fast_paths.FastPathDisabled, off.sim, fakes.FakeSurface(), "sim_to_game", 14))
    on = fast_paths.MultiDayButtons(True, record)
    assert "no approved probe record" in str(
        raises(fast_paths.FastPathDisabled, on.sim, fakes.FakeSurface(), "sim_to_game", 14))
    record.write_text(json.dumps({"sim_to_game": {"approved": True, "label": "SIM TO GAME",
                                                  "stops_at_season_end": False, "days_readable": True}}))
    assert on.approved("sim_to_game") is None, "a button that crosses the season end is never approved"
    record.write_text(json.dumps({"sim_to_game": {"approved": True, "label": "SIM TO GAME",
                                                  "stops_at_season_end": True, "days_readable": True}}))
    assert on.approved("sim_to_game")
    raises(fast_paths.FastPathDisabled, on.sim, fakes.FakeSurface(), "sim_to_game", 14)
    assert fast_paths.InProcessMod().available() is False
    raises(fast_paths.FastPathDisabled, fast_paths.InProcessMod().sim_days, Path("x"), 1)
    raises(fast_paths.FastPathDisabled, fast_paths.probe_click, fakes.FakeSurface(), "nonsense")

    labels = fast_paths.probe_labels(fakes.FakeSurface())
    assert set(labels) == set(fast_paths.GRID)

    assert ocr.same("TRAININGCAMP", "TRAINING CAMPS") and ocr.same("RUNAUDAYS", "RUN ALL DAYS")
    assert not ocr.same("SIMDAY", "SIMPRESEASON") and not ocr.same("", "SIMDAY")
    assert not ocr.same("OFFSEASON", "ENDSEASON")

    try:
        adapters.resolve(cfg, strict=True)
        raise AssertionError
    except adapters.NotConfigured as exc:
        assert "CV_SEASON" in str(exc) and "CV_STORE" in str(exc)
    loose = cfgmod.load(env={"CV_SEASON": "fakes:FakeSurface", "CV_STORE": "off", "CV_SAVE_WRITER": "off", "CV_EXPORTER": "off"}, dotenv=None)
    assert adapters.resolve(loose, strict=False)["store"].pending_changes("prep") == []
    try:
        adapters.resolve(cfgmod.load(env={"CV_SEASON": "no_such_module:X"}, dotenv=None), strict=False)
        raise AssertionError
    except adapters.NotConfigured:
        pass
    print("ok test_driver_fastpaths")


if __name__ == "__main__":
    main()


def test_read_label_waits_out_a_blank_first_read():
    from cv.driver import fast_paths
    reads = iter(["", "", "SIMPRESEASON"])

    class S:
        def button_text(self, point):
            return next(reads)

    assert fast_paths.read_label(S(), (0, 0)) == "SIMPRESEASON"


if __name__ == "__main__":
    test_read_label_waits_out_a_blank_first_read()
