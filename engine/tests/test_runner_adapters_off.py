"""ZenGM's default roster guard is off (it only repairs FBPB3 saves). The strict daily run used to refuse that as
"not configured: CV_GUARD", so the first ZenGM run never started. Every other piece stays strict."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cv import config as cfgmod  # noqa: E402
from cv.runner import adapters  # noqa: E402


class Season:
    def __init__(self, config):
        self.config = config


class Piece:
    def __init__(self, config):
        self.config = config


def main():
    here = Path(__file__).stem
    real = {"CV_SEASON": f"{here}:Season", "CV_STORE": f"{here}:Piece", "CV_SAVE_WRITER": f"{here}:Piece",
            "CV_EXPORTER": f"{here}:Piece"}
    zen = cfgmod.load(env={"CV_ENGINE": "zengm", **real}, dotenv=None)
    parts = adapters.resolve(zen, strict=True)
    assert isinstance(parts["guard"], adapters.NullGuard), "zengm runs strict with its guard off"

    for env, missing in (({"CV_ENGINE": "zengm", **real, "CV_STORE": "off"}, "CV_STORE"),
                         ({**real, "CV_GUARD": "off"}, "CV_GUARD")):
        try:
            adapters.resolve(cfgmod.load(env=env, dotenv=None), strict=True)
        except adapters.NotConfigured as exc:
            assert missing in str(exc) and ("CV_GUARD" not in str(exc) or missing == "CV_GUARD"), exc
        else:
            raise AssertionError(f"{missing} off must still refuse a strict run")
    print("ok test_runner_adapters_off")


if __name__ == "__main__":
    main()
