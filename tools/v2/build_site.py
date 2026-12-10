#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
JS_IMPORT = re.compile(r"""(\bfrom\s*|\bimport\s*\(?\s*)(['"])(\.{1,2}/[^'"?#]+\.js)\2""")
HTML_REF = re.compile(r"""\b(src|href)=(["'])([^"'?#:]+\.(?:css|js))\2""")
SKIP_NAMES = {"__pycache__", ".DS_Store"}


def short_hash(data):
    return hashlib.sha256(data).hexdigest()[:10]


def copy_web(out, with_sample, web=WEB, data_dir=None):
    def ignore(folder, names):
        skipped = {n for n in names if n in SKIP_NAMES or n.endswith(".test.mjs")}
        here = Path(folder).resolve()
        if here == web.resolve() and data_dir is not None:
            skipped.add("data")
        if not with_sample and here in ((web / "data").resolve(), Path(data_dir or web / "data").resolve()):
            skipped.add("sample")
        return skipped

    shutil.copytree(web, out, ignore=ignore, dirs_exist_ok=True)
    if data_dir is not None and Path(data_dir).exists():
        shutil.copytree(data_dir, out / "data", ignore=ignore, dirs_exist_ok=True)


def mirror_sample(out):
    sample = out / "data" / "sample"
    for f in sorted(sample.rglob("*")):
        target = out / "data" / f.relative_to(sample)
        if f.is_file() and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)


def copy_rules(out, root=ROOT):
    game_out = out / "data" / "game"
    game_out.mkdir(parents=True, exist_ok=True)
    for f in sorted((root / "game").glob("*.json")):
        shutil.copy2(f, game_out / f.name)
    content_out = out / "data" / "content"
    (content_out / "templates").mkdir(parents=True, exist_ok=True)
    for f in sorted((root / "content").glob("*.json")):
        shutil.copy2(f, content_out / f.name)
    for f in sorted((root / "content" / "templates").glob("*.json")):
        shutil.copy2(f, content_out / "templates" / f.name)


def write_config(out, env=None):
    env = os.environ if env is None else env
    url = env.get("CV_SUPABASE_URL", "").strip()
    key = env.get("CV_SUPABASE_ANON_KEY", "").strip()
    if not (url or key):
        return False
    body = {"supabaseUrl": url, "supabaseAnonKey": key}
    (out / "config.js").write_text("window.CV_CONFIG = " + json.dumps(body, indent=2) + ";\n", encoding="utf-8")
    return True


def bust_js(out):
    done = {}
    visiting = set()

    def visit(path):
        path = path.resolve()
        if path in done:
            return done[path]
        if path in visiting or not path.exists():
            return short_hash(path.read_bytes()) if path.exists() else "missing"
        visiting.add(path)
        text = path.read_text(encoding="utf-8")

        def swap(m):
            target = (path.parent / m.group(3)).resolve()
            if not target.exists():
                return m.group(0)
            return f"{m.group(1)}{m.group(2)}{m.group(3)}?v={visit(target)}{m.group(2)}"

        text = JS_IMPORT.sub(swap, text)
        path.write_text(text, encoding="utf-8")
        visiting.discard(path)
        done[path] = short_hash(text.encode("utf-8"))
        return done[path]

    for js in sorted(out.rglob("*.js")):
        if "data" not in js.relative_to(out).parts[:1]:
            visit(js)
    return done


def bust_html(out, js_hashes):
    for page in sorted(out.glob("*.html")):
        text = page.read_text(encoding="utf-8")

        def swap(m):
            target = (page.parent / m.group(3)).resolve()
            if not target.exists():
                return m.group(0)
            digest = js_hashes.get(target) or short_hash(target.read_bytes())
            return f"{m.group(1)}={m.group(2)}{m.group(3)}?v={digest}{m.group(2)}"

        page.write_text(HTML_REF.sub(swap, text), encoding="utf-8")


def build(out, with_sample=False, root=ROOT, data_dir=None, env=None, log=print):
    out, root = Path(out).resolve(), Path(root).resolve()
    web = root / "web"
    if out == web or out == root or root in out.parents and out.parts[-1] in ("web", "game", "content"):
        raise SystemExit(f"refusing to build into {out}")
    if out.exists():
        shutil.rmtree(out)
    copy_web(out, with_sample, web, data_dir)
    if with_sample:
        mirror_sample(out)
    copy_rules(out, root)
    configured = write_config(out, env)
    bust_html(out, bust_js(out))
    files = sum(1 for p in out.rglob("*") if p.is_file())
    log(f"built {out} ({files} files, config {'from env' if configured else 'placeholder'}, sample {'on' if with_sample else 'off'})")
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Assemble the deployable Cheezeyverse site.")
    parser.add_argument("out", nargs="?", default=str(ROOT / "var" / "site"), help="output folder (wiped first)")
    parser.add_argument("--with-sample", action="store_true", help="include web/data/sample and serve it where real data is missing")
    args = parser.parse_args(argv)
    build(args.out, args.with_sample)


if __name__ == "__main__":
    sys.exit(main())
