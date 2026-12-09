"""Fast-forward the universe a number of whole seasons through the running panel.

Each season, in order:
  1. the offseason (rollover, promotions, draft, free agency) - POST /api/offseason/start
  2. one Discord recap of the season just finished (the only post; everything else is muted)
  3. autospend - every active character spends his banked points on his build
  4. the regular season in one calendar run to its last day - POST /api/calendar/start
  5. autospend again, then the playoffs - POST /api/sim/start allow_season_end
  6. a check that every league's playoffs are fully played

It stops at the first failure and says so (terminal, universe/fast_forward.log, and one forced
Discord line). It never retries: a failed run leaves a recovery journal that a person reconciles.

    python tools/fast_forward.py --seasons 20
    python tools/fast_forward.py --seasons 1 --start-with regular   # resume mid-season
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commissioner import notify                                        # noqa: E402

PANEL = "http://127.0.0.1:5095"
LOG = ROOT / "universe" / "fast_forward.log"
PLAYOFF_DAYS = 70


class Stop(Exception):
    pass


def log(msg):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def call(method, path, body=None, timeout=300):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(PANEL + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return json.loads(exc.read() or b"{}") | {"_http": exc.code}
        except Exception:
            return {"ok": False, "_http": exc.code, "error": str(exc)}


def wait_idle(run_id=None, label="", limit=6 * 3600):
    time.sleep(15)
    t0 = time.time()
    last = 0
    while time.time() - t0 < limit:
        try:
            st = call("GET", "/healthz", timeout=30)
        except Exception:
            st = {}
        if st.get("ok") and not st.get("busy"):
            break
        if time.time() - last > 600:
            log(f"  {label} still running ({int(time.time() - t0)} s)")
            last = time.time()
        time.sleep(20)
    else:
        raise Stop(f"{label} did not finish within {limit} s")
    state = call("GET", "/api/state", timeout=120)
    run = state.get("run") or {}
    if run_id and run.get("id") != run_id:
        return run
    return run


def calendar():
    d = call("GET", "/api/calendar", timeout=300)
    if not d.get("ok"):
        raise Stop(f"calendar unreadable: {d.get('error')}")
    return d


def unplayed(d, phase):
    return {L["key"]: sum(1 for g in L["games"] if g["phase"] == phase and not g["played"])
            for L in d["leagues"]}


def offseason(season_hint):
    r = call("POST", "/api/offseason/start", {"confirm": True})
    if not r.get("ok"):
        raise Stop(f"offseason refused: {r.get('error')}")
    rid = r["run"]["id"]
    log(f"offseason started (run {rid})")
    wait_idle(rid, "offseason")
    res = call("GET", f"/api/offseason/result?run={rid}", timeout=120)
    run = res.get("run") or {}
    if run.get("status") != "ok":
        raise Stop(f"offseason ended {run.get('status')}: {res.get('error') or run.get('error')}")
    log(f"offseason ok in {run.get('elapsed')} s")
    return res.get("result") or {}


def recap(result):
    lines = []
    for key in ("season_takeaways", "takeaways"):
        v = result.get(key)
        if isinstance(v, list) and v:
            lines = [str(x) for x in v]
            break
    season = result.get("season")
    head = f"**Fast-forward: season {season} is in the books.**" if season else "**Season done.**"
    body = "\n".join([head] + lines)
    notify.post(body[:1900], log=log, force=True)


def spend():
    try:
        from tools import autospend
        out = autospend.run(log=lambda m: log("  " + m))
        log(f"autospend: {sum(r['spent'] for r in out)} points across {len(out)} characters")
    except Exception as exc:                                           # noqa: BLE001
        log(f"autospend failed ({exc.__class__.__name__}: {exc}) - carrying on without it")


def regular_season():
    d = calendar()
    left = unplayed(d, "Regular Season")
    if not any(left.values()):
        log("regular season already played")
        return
    ref = max(d["leagues"], key=lambda L: L["last"])
    target = ref["last"]
    p = call("POST", "/api/calendar/plan", {"reference": ref["key"], "target": target}, timeout=300)
    if not p.get("ok"):
        raise Stop(f"calendar plan refused: {p.get('error')}")
    r = call("POST", "/api/calendar/start",
             {"token": d["token"], "reference": ref["key"], "target": target}, timeout=300)
    if not r.get("ok"):
        raise Stop(f"calendar run refused: {r.get('error')}")
    rid = r["run"]["id"]
    log(f"regular season: calendar run to {target} (run {rid}, {r['run'].get('days')} days)")
    run = wait_idle(rid, "regular season")
    if run.get("status") != "ok":
        raise Stop(f"regular season run ended {run.get('status')}: {run.get('error')}")
    left = unplayed(calendar(), "Regular Season")
    if any(left.values()):
        log(f"regular season has {left} unplayed - the playoff run finishes them")
    log(f"regular season run ok in {run.get('elapsed')} s")


def playoffs():
    d = calendar()
    # Only the leagues still playing: one that has finished its postseason is at season end, and
    # asking it for more days is a refusal (a resumed run after one league failed hits this).
    todo = [L["key"] for L in d["leagues"]
            if any(g["phase"] == "Playoffs" and not g["played"] for g in L["games"])
            or not any(g["phase"] == "Playoffs" for g in L["games"])]
    if not todo:
        log("playoffs already played")
        return
    r = call("POST", "/api/sim/start", {"days": PLAYOFF_DAYS, "allow_season_end": True,
                                        "leagues": todo})
    if not r.get("ok"):
        raise Stop(f"playoff run refused: {r.get('error')}")
    rid = r["run"]["id"]
    log(f"playoffs: {PLAYOFF_DAYS} days for {', '.join(todo)} (run {rid})")
    run = wait_idle(rid, "playoffs")
    if run.get("status") != "ok":
        raise Stop(f"playoff run ended {run.get('status')}: {run.get('error')}")
    d = calendar()
    left = unplayed(d, "Playoffs")
    if any(left.values()):
        raise Stop(f"playoffs not finished: {left}")
    log(f"playoffs ok in {run.get('elapsed')} s; " + ", ".join(
        f"{L['key']} {L['season']} day {L['day']}" for L in d["leagues"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seasons", type=int, default=1)
    ap.add_argument("--start-with", choices=("offseason", "regular", "playoffs"), default="offseason")
    a = ap.parse_args(argv)
    notify.MUTE_FLAG.write_text("fast-forward running\n", encoding="utf-8")
    stage = a.start_with
    try:
        for n in range(a.seasons):
            log(f"=== season {n + 1} of {a.seasons}")
            if stage == "offseason":
                result = offseason(None)
                recap(result)
                stage = "regular"
            if stage == "regular":
                spend()
                regular_season()
                stage = "playoffs"
            if stage == "playoffs":
                spend()
                playoffs()
                stage = "offseason"
        log("fast-forward finished")
    except Stop as exc:
        log(f"STOPPED: {exc}")
        notify.post(f"Fast-forward stopped: {exc}"[:1900], log=log, force=True)
        return 1
    except Exception as exc:                                           # noqa: BLE001
        log(f"CRASHED: {exc.__class__.__name__}: {exc}")
        notify.post(f"Fast-forward crashed: {exc.__class__.__name__}: {exc}"[:1900], log=log, force=True)
        return 2
    finally:
        notify.MUTE_FLAG.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
