import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv import config as cfgmod  # noqa: E402
from cv.runner import remote  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402


def test_tick_and_pause():
    with tempfile.TemporaryDirectory() as tmp:
        config = cfgmod.load(env={"CV_DATA_DIR": tmp}, dotenv=None)
        gw = MemoryGateway()
        ran = []
        assert remote.tick(config, lambda: ran.append(1), gw, log=lambda m: None) is False
        gw.set_setting("run_now_requested", True)
        gw.set_setting("sims_paused", True)
        assert remote.paused(config, gw) and remote.tick(config, lambda: ran.append(1), gw, log=lambda m: None) is False
        gw.set_setting("sims_paused", False)
        assert remote.tick(config, lambda: ran.append(1), gw, log=lambda m: None) is True and ran == [1]
        assert gw.settings()["run_now_requested"] is False
        assert remote.watch(config, lambda: ran.append(2), once=True, gateway=gw, log=lambda m: None) == 0 and ran == [1]
        gw.set_setting("run_now_requested", "2099-01-01T00:00:00+00:00")
        assert remote.tick(config, lambda: 3, gw, log=lambda m: None) is False
        assert gw.settings()["run_now_requested"], "a busy run leaves the request for the next poll"
        assert remote.tick(config, lambda: 1, gw, log=lambda m: None) is True
        assert gw.settings()["run_now_requested"] is False, "a run that happened, even a failed one, clears it"


if __name__ == "__main__":
    test_tick_and_pause()
    print("ok test_runner_remote")
