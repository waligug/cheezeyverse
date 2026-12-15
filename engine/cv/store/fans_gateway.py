"""Fan log and brand deal rows (cv2_fan_log, cv2_brand_deals) for both gateways."""
from __future__ import annotations

from .rest import in_list

BRAND_OPEN = ("offered", "active")


class FansMemory:
    def _fans_tables(self):
        return self.__dict__.setdefault("fan_log", {}), self.__dict__.setdefault("brand_deals", {})

    def put_fan_log(self, rows):
        log, _ = self._fans_tables()
        for r in rows:
            log[(r["player_id"], r["sim_id"])] = dict(r)

    def put_brand_offers(self, rows):
        _, deals = self._fans_tables()
        for r in rows:
            if not any(d["key"] == r["key"] for d in deals.values()):
                new_id = len(deals) + 1
                deals[new_id] = dict(r, id=new_id)
        return {d["key"]: d["id"] for d in deals.values() if d["key"] in {r["key"] for r in rows}}

    def brand_status(self, ids):
        _, deals = self._fans_tables()
        return {i: deals[i]["status"] for i in ids if i in deals}

    def update_brand(self, updates):
        _, deals = self._fans_tables()
        for did, (expect, fields) in updates.items():
            if deals.get(did, {}).get("status") == expect:
                deals[did].update(fields)


class FansRest:
    def put_fan_log(self, rows):
        if rows:
            self.rest.insert("cv2_fan_log", rows, conflict="player_id,sim_id")

    def put_brand_offers(self, rows):
        if not rows:
            return {}
        self.rest.insert("cv2_brand_deals", rows, conflict="key", ignore=True)
        found = {}
        for sim_id in sorted({r["offered_sim_id"] for r in rows}):
            for d in self.rest.select("cv2_brand_deals", columns="id,key", match={"offered_sim_id": sim_id}):
                found[d["key"]] = d["id"]
        return {k: v for k, v in found.items() if k in {r["key"] for r in rows}}

    def brand_status(self, ids):
        if not ids:
            return {}
        return {d["id"]: d["status"] for d in self.rest.select("cv2_brand_deals", columns="id,status",
                                                               extra={"id": in_list(sorted(ids))})}

    def update_brand(self, updates):
        for did, (expect, fields) in updates.items():
            self.rest.patch("cv2_brand_deals", {"id": did, "status": expect}, fields)
