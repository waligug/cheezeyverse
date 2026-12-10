import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv import config as cfgmod  # noqa: E402
from cv.runner import control, remote  # noqa: E402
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



def test_local_pause_blocks_run_now():
    with tempfile.TemporaryDirectory() as tmp:
        config = cfgmod.load(env={"CV_DATA_DIR": tmp}, dotenv=None)
        gw, ran = MemoryGateway(), []
        gw.set_setting("run_now_requested", True)
        control.pause(config, "test")
        assert remote.tick(config, lambda: ran.append(1), gw, log=lambda m: None) is False and ran == []
        assert gw.settings()["run_now_requested"], "the request waits for resume"
        control.resume(config)
        assert remote.tick(config, lambda: ran.append(1) or 0, gw, log=lambda m: None) is True and ran == [1]


def test_tick_error_does_not_skip_daily():
    class Broken:
        def settings(self):
            raise RuntimeError("supabase down")
    with tempfile.TemporaryDirectory() as tmp:
        config = cfgmod.load(env={"CV_DATA_DIR": tmp, "CV_RUN_HOUR": "0"}, dotenv=None)
        logs, daily = [], []
        remote.watch(config, lambda: 0, once=True, gateway=Broken(), log=logs.append, daily=lambda: daily.append(1) or 0)
        assert daily == [1] and any("supabase down" in m for m in logs)


if __name__ == "__main__":
    test_tick_and_pause()
    test_local_pause_blocks_run_now()
    test_tick_error_does_not_skip_daily()
    print("ok test_runner_remote")
