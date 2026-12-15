"""Fans v2 to and from the cv2_* tables: the on switch, picks and drops of brand deals, the fan log."""
from __future__ import annotations

ROW_FIELDS = ("status", "sims_left", "paid", "goals_hit")


def switch_on(hub):
    settings = getattr(hub.gateway, "settings", None)
    return bool(settings) and settings().get("fans_v2_enabled") in (True, "true")


def deals_of(player):
    return (player.get("brand") or {}).get("deals", {}).values()


def friends(uni):
    return [p for p in uni["players"].values() if p.get("friend") and p.get("db_id")]


def pull(hub):
    """Before a sim is filed: is fans v2 on, and what did players do with their brand offers and deals."""
    uni = hub.uni
    uni["fans_v2"] = switch_on(hub)
    if not uni["fans_v2"] or not hasattr(hub.gateway, "brand_status"):
        return
    live = [d for p in friends(uni) for d in deals_of(p)
            if d.get("db_id") and d["status"] in ("offered", "active")]
    seen = hub.gateway.brand_status([d["db_id"] for d in live])
    for d in live:
        if d["db_id"] in seen:
            d["db_status"] = seen[d["db_id"]]


def offer_row(player, deal, sim_db_id):
    return {"key": deal["key"], "player_id": player["db_id"], "brand_id": deal["brand"], "name": deal["name"],
            "blurb": deal.get("pitch", ""), "level": deal["level"], "tier": deal["tier"], "pay": deal["pay"],
            "sims": deal["sims"], "sims_left": deal["sims_left"], "exposure": deal["exposure"],
            "goal": deal.get("goal") or {}, "status": deal["status"], "offered_sim_id": sim_db_id,
            "expires_seq": deal["expires_no"]}


def push(hub, sim_db_id):
    uni, gw = hub.uni, hub.gateway
    if not hasattr(gw, "put_fan_log"):
        return
    log = []
    for p in friends(uni):
        st = p.get("fan_state") or {}
        for row in st.get("pending", []):
            sim = uni.get("db", {}).get("sims", {}).get(row["sim_id"]) or sim_db_id
            log.append({"player_id": p["db_id"], "sim_id": sim, "season": row["season"], "level": row["level"], "team": row.get("team"),
                        "total": row["total"], "split": row["split"], "sources": row["sources"], "moments": row["moments"]})
    gw.put_fan_log(log)
    for p in friends(uni):
        if p.get("fan_state"):
            p["fan_state"]["pending"] = []
    fresh, updates = [], {}
    for p in friends(uni):
        for d in deals_of(p):
            if not d.get("db_id"):
                fresh.append((p, d))
            elif d.get("dirty"):
                updates[d["db_id"]] = (d.get("db_status") or "offered", {k: d[k] for k in ROW_FIELDS})
    if fresh:
        ids = gw.put_brand_offers([offer_row(p, d, sim_db_id) for p, d in fresh])
        for p, d in fresh:
            d["db_id"] = ids.get(d["key"])
            d["db_status"] = d["status"]
            d["dirty"] = d["status"] != "offered"
            if d["dirty"] and d["db_id"]:
                updates[d["db_id"]] = ("offered", {k: d[k] for k in ROW_FIELDS})
    if updates:
        gw.update_brand(updates)
    for p in friends(uni):
        for d in deals_of(p):
            if d.get("db_id") and d["db_id"] in updates:
                d["db_status"], d["dirty"] = d["status"], False

