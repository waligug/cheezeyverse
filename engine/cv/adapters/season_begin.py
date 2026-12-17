from ..store.rows import DB_SIM_KIND
from ..season import pacing, training
from . import friends as fr


def ensure_sim_begun(hub):
    uni = hub.uni
    planned = uni.get("planned")
    if not planned or (uni["db"].get("current") or {}).get("key") == planned["key"]:
        return
    calendar = uni["calendar"]
    number = uni["calendar"]["sims_in_phase"] + 1
    seq = uni.get("sim_no_global", 0) + 1  # as outbound scheduled it; the count moves on at ingest, after the claim
    db_id = hub.gateway.begin_sim(DB_SIM_KIND.get(planned["kind"], planned["kind"]), calendar["season"], number, seq=seq)
    # the weeks and flags are read once, right after the claim, and saved with it: a restart reuses this copy
    weeks = {pid: dict(w) for pid, w in hub.gateway.week(db_id).items()}
    flags = pacing.read_flags(hub.gateway)
    uni["db"]["sims"][planned["key"]] = db_id
    uni["db"]["current"] = {"key": planned["key"], "id": db_id}
    uni["db"]["weeks"] = {"key": planned["key"], "rows": weeks}
    uni["db"]["pacing_flags"] = {"key": planned["key"], "flags": flags}
    hub.save()


def claim_and_pull(hub):
    """Claims the planned sim, then reads what friends set for exactly that sim, once. Every league and the settlement
    use those inputs, also after a restart. The site refuses changes for a sim once it is claimed."""
    uni = hub.uni
    ensure_sim_begun(hub)
    key = (uni.get("planned") or {}).get("key")
    if (uni.get("pulled_for") == key) if key else hub.pulled:
        return
    snap = uni["db"].get("weeks") or {}
    fr.pull_friends(hub, (uni["db"].get("sims") or {}).get(key) if key else None,
                    weeks=snap["rows"] if key and snap.get("key") == key else None)
    flags = pacing.snapshot_flags(uni, key)
    for p in fr.friends_of(uni, status="active"):
        pacing.prepare_friend(p, key, flags)
    sliders = (getattr(hub, "content", None) or {}).get("sliders")
    if sliders:  # every engine reads tendencies built from this sim's sliders, not the ones settled last sim
        for p in fr.friends_of(uni, status="active"):
            training.apply_tendencies(p, sliders)
    uni["pulled_for"] = key
    hub.save()
