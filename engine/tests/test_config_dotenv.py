import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv import config as cfgmod  # noqa: E402


def test_dotenv_reaches_os_environ_without_overriding():
    d = Path(tempfile.mkdtemp())
    (d / ".env").write_text("CV_TEST_DOTENV_A=from_file\nCV_TEST_DOTENV_B=from_file\n", encoding="utf-8")
    os.environ.pop("CV_TEST_DOTENV_A", None)
    os.environ["CV_TEST_DOTENV_B"] = "from_env"
    try:
        cfgmod.load(dotenv=d / ".env")
        assert os.environ["CV_TEST_DOTENV_A"] == "from_file"
        assert os.environ["CV_TEST_DOTENV_B"] == "from_env"
    finally:
        os.environ.pop("CV_TEST_DOTENV_A", None)
        os.environ.pop("CV_TEST_DOTENV_B", None)


def test_explicit_env_leaves_os_environ_alone():
    d = Path(tempfile.mkdtemp())
    (d / ".env").write_text("CV_TEST_DOTENV_C=x\n", encoding="utf-8")
    cfgmod.load(env={}, dotenv=d / ".env")
    assert "CV_TEST_DOTENV_C" not in os.environ


if __name__ == "__main__":
    test_dotenv_reaches_os_environ_without_overriding()
    test_explicit_env_leaves_os_environ_alone()
    print("2 tests passed")
