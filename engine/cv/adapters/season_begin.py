from ..store.rows import DB_SIM_KIND


def ensure_sim_begun(hub):
    uni = hub.uni
    planned = uni.get("planned")
    if not planned or (uni["db"].get("current") or {}).get("key") == planned["key"]:
        return
    calendar = uni["calendar"]
    number = uni["calendar"]["sims_in_phase"] + 1
    db_id = hub.gateway.begin_sim(DB_SIM_KIND.get(planned["kind"], planned["kind"]), calendar["season"], number)
    uni["db"]["sims"][planned["key"]] = db_id
    uni["db"]["current"] = {"key": planned["key"], "id": db_id}
    hub.save()
