"""Review 3, finding 2 (engine half): the friend's week is read once, as part of the claim. A restart after the read
but before the next save uses what was read then, even if the database row changed in between."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
import test_e2e_fake_game as e2e  # noqa: E402
import test_recovery as rec  # noqa: E402
from cv.adapters import friends as fr  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.season import training  # noqa: E402


def run_with_crash(crash_at):
    w = rec.world()
    rec.run_clean(w)
    g, svc = w["gateway"], w["svc"]
    rec.act(w)
    sid = next(i for i, s in sorted(g.sims.items()) if s["status"] == "scheduled")
    g.weeks[e2e.FRIEND_DB_ID, sid]["sliders"] = {"threes": 1, "attack_rim": 1}
    reads, rims = [], []
    real_week, real_pull, real_phase = g.week, fr.pull_friends, svc.game.run_phase
    g.week = lambda k: (reads.append(k), real_week(k))[1]
    svc.game.run_phase = lambda *a, **kw: (rims.append(rec.game_rim(w["hub"])), real_phase(*a, **kw))[1]

    def crashing_pull(hub, *a, **kw):
        fr.pull_friends = real_pull
        if crash_at == "after_read":
            real_pull(hub, *a, **kw)
        g.weeks[e2e.FRIEND_DB_ID, sid]["sliders"] = {"threes": 1, "attack_rim": -1}  # a write that lands late
        raise rfakes.Crash(crash_at)
    fr.pull_friends = crashing_pull
    try:
        try:
            code = daily.run_daily(svc, force=True, **rec.QUIET)
        except rfakes.Crash:
            rec.new_process(w)
            code = daily.run_daily(svc, force=True, **rec.QUIET)
    finally:
        fr.pull_friends = real_pull
    assert code == 0, rec.LOG[-4:]
    return reads, rims, sid


def test_restart_after_the_week_read_reads_nothing_again():
    reads, rims, sid = run_with_crash("after_read")
    assert reads == [sid], f"the week was read {len(reads)} times: {reads}"
    assert rims and all(r > 1 for r in rims), f"the games played the late write, not the week read at the claim: {rims}"


def test_restart_before_the_friends_are_read_still_uses_the_claimed_week():
    reads, rims, sid = run_with_crash("before_read")
    assert reads == [sid], f"the week was read {len(reads)} times: {reads}"
    assert rims and all(r > 1 for r in rims), rims


def test_tendencies_follow_this_sims_sliders_before_any_league_reads_them():
    """FBPB3 reads tendencies when it applies pending changes, so the claim rebuilds them from this sim's sliders."""
    seen = []
    for want in (-1, 1):
        w = rec.world()
        rec.run_clean(w)
        g, svc = w["gateway"], w["svc"]
        rec.act(w)
        sid = next(i for i, s in sorted(g.sims.items()) if s["status"] == "scheduled")
        g.weeks[e2e.FRIEND_DB_ID, sid]["sliders"] = {"threes": want, "physical": want}
        got, real_changes = [], fr.changes_for

        def changes_for(uni, league, problems=None):
            if not got:
                p = e2e.friend(w["hub"])
                fresh = {k: dict(v) if isinstance(v, dict) else v for k, v in p.items()}
                training.apply_tendencies(fresh, w["hub"].content["sliders"])
                got.append((dict(p["tendencies"]), fresh["tendencies"]))
            return real_changes(uni, league, problems)
        fr.changes_for = changes_for
        try:
            assert daily.run_daily(svc, force=True, **rec.QUIET) == 0, rec.LOG[-4:]
        finally:
            fr.changes_for = real_changes
        read, expected = got[0]
        assert read == expected, f"week {want}: the save got last sim's tendencies {read}, not {expected}"
        seen.append(read)
    assert seen[0] != seen[1], f"opposite weeks gave the same tendencies: {seen}"


if __name__ == "__main__":
    test_tendencies_follow_this_sims_sliders_before_any_league_reads_them()
    test_restart_after_the_week_read_reads_nothing_again()
    test_restart_before_the_friends_are_read_still_uses_the_claimed_week()
    print("ok test_claim_week")
