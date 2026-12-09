import dataclasses
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.runner import publish  # noqa: E402
from cv.runner.notify import EventLog  # noqa: E402

os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                  GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def main():
    root = Path(tempfile.mkdtemp())
    remote, repo, data = root / "remote.git", root / "repo", root / "data"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    (repo / "README").write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")

    (data / "leagues" / "prep").mkdir(parents=True)
    (data / "sample").mkdir()
    (data / "universe.json").write_text('{"day": 14}')
    (data / "leagues" / "prep" / "standings.json").write_text("[]")
    (data / "sample" / "fixture.json").write_text("{}")

    cfg = dataclasses.replace(rfakes.make_config(root / "cfg"), repo=repo, web_data_dir=data,
                              pages_worktree=root / "pages")
    assert publish.publish_now(cfg, "first") is True
    shown = git(remote, "ls-tree", "-r", "--name-only", "gh-pages").split()
    assert shown == ["data/leagues/prep/standings.json", "data/universe.json"], shown
    assert publish.publish_now(cfg) is False, "nothing new, nothing pushed"

    (data / "universe.json").write_text('{"day": 28}')
    assert publish.publish_now(cfg, "second") is True
    assert git(remote, "show", "gh-pages:data/universe.json") == '{"day": 28}'
    assert git(repo, "status", "--porcelain").strip() == "", "the working tree is never touched"
    assert git(remote, "log", "--format=%s", "gh-pages").split("\n")[:2] == ["second", "first"]

    events = EventLog(cfg.events_path)
    assert publish.run_publisher(cfg, events, "third") == 0
    assert events.read()[-1]["type"] == "publish_done"

    broken = dataclasses.replace(cfg, web_data_dir=root / "missing")
    assert publish.run_publisher(broken, events) == 1
    last = events.read()[-1]
    assert last["type"] == "sim_failed" and last["payload"]["step"] == "publish"
    print("ok test_runner_publish")


if __name__ == "__main__":
    main()
