import dataclasses
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.runner import publish  # noqa: E402
from cv.runner.lock import SaveLock  # noqa: E402
from cv.runner.notify import EventLog  # noqa: E402

os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                  GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


REAL = Path(__file__).resolve().parents[2]


def seed_repo(repo):
    (repo / "tools" / "v2").mkdir(parents=True)
    shutil.copy2(REAL / "tools" / "v2" / "build_site.py", repo / "tools" / "v2" / "build_site.py")
    (repo / "web" / "js" / "lib").mkdir(parents=True)
    (repo / "web" / "data" / "sample").mkdir(parents=True)
    (repo / "web" / "index.html").write_text('<script type="module" src="js/home.js"></script>')
    (repo / "web" / "js" / "home.js").write_text("import { x } from './lib/x.js';\n")
    (repo / "web" / "js" / "lib" / "x.js").write_text("export const x = 1;\n")
    (repo / "web" / "js" / "lib" / "x.test.mjs").write_text("")
    (repo / "web" / "data" / "sample" / "universe.json").write_text("{}")
    for folder in ("game", "content", "content/templates"):
        (repo / folder).mkdir(exist_ok=True)
    (repo / "game" / "tree.json").write_text("{}")
    (repo / "content" / "challenges.json").write_text("[]")


def main():
    root = rfakes.temp_dir()
    remote, repo, data = root / "remote.git", root / "repo", root / "data"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    seed_repo(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")

    old = root / "old-pages"
    subprocess.run(["git", "init", "-q", "-b", "gh-pages", str(old)], check=True)
    (old / "archive" / "v1").mkdir(parents=True)
    (old / "archive" / "v1" / "index.html").write_text("v1 lives here")
    (old / "stale.html").write_text("old v1 root page")
    git(old, "add", "-A")
    git(old, "commit", "-qm", "v1")
    git(old, "push", "-q", str(remote), "gh-pages")

    (data / "leagues" / "prep").mkdir(parents=True)
    (data / "sample").mkdir()
    (data / "universe.json").write_text('{"day": 14}')
    (data / "leagues" / "prep" / "standings.json").write_text("[]")
    (data / "sample" / "fixture.json").write_text("{}")

    cfg = dataclasses.replace(rfakes.make_config(root / "cfg"), repo=repo, web_data_dir=data,
                              pages_worktree=root / "pages")
    assert publish.publish_now(cfg, "first") is True
    shown = set(git(remote, "ls-tree", "-r", "--name-only", "gh-pages").split())
    assert {"index.html", "js/home.js", "js/lib/x.js", "data/universe.json", "data/leagues/prep/standings.json",
            "data/game/tree.json", "data/content/challenges.json", ".nojekyll"} <= shown, shown
    assert "archive/v1/index.html" in shown and git(remote, "show", "gh-pages:archive/v1/index.html") == "v1 lives here"
    assert not any("sample" in f or f.endswith(".test.mjs") for f in shown), shown
    assert "stale.html" not in shown, "the old root is replaced by the v2 site"
    assert "?v=" in git(remote, "show", "gh-pages:index.html"), "the built site is published, not the raw web folder"
    assert publish.publish_now(cfg) is False, "nothing new, nothing pushed"

    (data / "universe.json").write_text('{"day": 28}')
    assert publish.publish_now(cfg, "second") is True
    assert git(remote, "show", "gh-pages:data/universe.json") == '{"day": 28}'
    assert git(remote, "show", "gh-pages:archive/v1/index.html") == "v1 lives here"
    assert git(repo, "status", "--porcelain").strip() == "", "the working tree is never touched"
    assert git(remote, "log", "--format=%s", "gh-pages").split("\n")[:3] == ["second", "first", "v1"]

    events = EventLog(cfg.events_path)
    assert publish.run_publisher(cfg, events, "third") == 0
    assert events.read()[-1]["type"] == "publish_done" and events.read()[-1]["payload"]["message"] == "third"
    held = SaveLock(cfg.data_dir / "publish.lock")
    assert held.acquire()
    try:
        assert publish.run_publisher(cfg, events, "fourth") == 3, "busy has its own exit code"
    finally:
        held.release()
    assert events.read()[-1]["type"] == "publish_busy" and events.read()[-1]["payload"]["message"] == "fourth"

    broken = dataclasses.replace(cfg, web_data_dir=root / "missing")
    assert publish.run_publisher(broken, events) == 1
    last = events.read()[-1]
    assert last["type"] == "sim_failed" and last["payload"]["step"] == "publish"
    print("ok test_runner_publish")


if __name__ == "__main__":
    main()
