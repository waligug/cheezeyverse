"""The user-facing cv2_* tables: RestGateway over PostgREST, MemoryGateway for tests."""
from __future__ import annotations

from datetime import datetime, timezone

from .fans_gateway import FansMemory, FansRest
from .rest import in_list

LIVE = ("pending", "active")
MOVE_OPEN = ("open", "offered")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MemoryGateway(FansMemory):
    def __init__(self, players=None):
        self.players = {p["id"]: dict(p) for p in (players or [])}
        self.nodes, self.weeks, self.deals, self.sims = {}, {}, {}, {}
        self.ledger, self.offers, self.results, self.college = {}, {}, {}, {}
        self.contracts, self.moves, self.transfer_offers = {}, {}, {}
        self.draft, self.news, self.settings_data, self.updates = {}, {}, {}, []
        self.balances = {p["id"]: p.get("points", 0) for p in (players or [])}
        self._ids = {"sim": 0, "deal": 0}

    def settings(self):
        return dict(self.settings_data)

    def set_setting(self, key, value):
        self.settings_data[key] = value

    def live_players(self):
        out = []
        for pid, row in self.players.items():
            if row.get("status") in LIVE:
                out.append(dict(row, points=self.balances[pid], nodes=sorted(self.nodes.get(pid, [])),
                                deals=[d for d in self.deals.values() if d["player_id"] == pid and not d["resolved"]]))
        return out

    def week(self, sim_id):
        return {pid: w for (pid, sid), w in self.weeks.items() if sid == sim_id}

    def _new_sim(self, **fields):
        self._ids["sim"] += 1
        self.sims[self._ids["sim"]] = {"id": self._ids["sim"], "status": "scheduled", "summary": {}, **fields}
        return self._ids["sim"]

    def begin_sim(self, kind, season, number, started_at=None):
        for sid, sim in sorted(self.sims.items()):
            if sim["status"] == "running" and (sim["season"], sim["number"], sim["kind"]) == (season, number, kind):
                return sid
        scheduled = next((sid for sid, s in sorted(self.sims.items()) if s["status"] == "scheduled"), None)
        sid = scheduled or self._new_sim(kind=kind, season=season, number=number, scheduled_at=None)
        self.sims[sid].update(status="running", kind=kind, season=season, number=number, started_at=started_at or now_iso())
        return sid

    def finish_sim(self, sim_id, status, summary):
        self.sims[sim_id].update(status=status, summary=summary, finished_at=now_iso())

    def schedule_sim(self, kind, season, number, scheduled_at, seq=None):
        for sid, sim in sorted(self.sims.items()):
            if sim["status"] == "scheduled":
                sim["seq"] = seq
                return sid
        return self._new_sim(kind=kind, season=season, number=number, scheduled_at=scheduled_at, seq=seq)

    def add_ledger(self, sim_id, entries):
        added = 0
        for e in entries:
            if (e["player_id"], e["key"]) in self.ledger:
                continue
            if self.balances[e["player_id"]] + e["delta"] < 0:
                raise ValueError(f"ledger entry {e['key']} would take {e['player_id']} below zero")
            self.ledger[(e["player_id"], e["key"])] = dict(e, sim_id=sim_id)
            self.balances[e["player_id"]] += e["delta"]
            added += 1
        return added

    def put_challenge_offers(self, sim_id, rows):
        for r in rows:
            self.offers.setdefault((sim_id, r["player_id"], r["challenge_id"]), dict(r, sim_id=sim_id))

    def put_challenge_results(self, sim_id, rows):
        for r in rows:
            self.results[(sim_id, r["player_id"], r["challenge_id"])] = dict(r, sim_id=sim_id)

    def put_deals(self, rows):
        ids = {}
        for r in rows:
            key = (r["player_id"], r["card_id"], r["dealt_sim_id"])
            if key not in self.deals_by_key():
                self._ids["deal"] += 1
                self.deals[self._ids["deal"]] = dict(r, id=self._ids["deal"], answer=None, resolved=False)
            ids[(r["player_id"], r["card_id"])] = self.deals_by_key()[key]["id"]
        return ids

    def deals_by_key(self):
        return {(d["player_id"], d["card_id"], d["dealt_sim_id"]): d for d in self.deals.values()}

    def answer(self, deal_id, option):
        self.deals[deal_id]["answer"] = option

    def resolve_deals(self, rows):
        for r in rows:
            self.deals[r["id"]].update(resolved=True, result=r["result"])

    def put_college_offers(self, rows):
        for r in rows:
            self.college.setdefault((r["player_id"], r["team"], r["sim_id"]), dict(r, status="offered"))

    def put_contract_offers(self, rows):
        for r in rows:
            self.contracts.setdefault((r["player_id"], r["season"], r["team"]), dict(r, status="offered"))

    def put_draft(self, season, level, board, picks):
        self.draft[(season, level)] = {"board": list(board), "picks": list(picks)}

    def add_news(self, rows):
        for r in rows:
            self.news.setdefault(r["key"], dict(r))

    def update_players(self, updates):
        for pid, fields in updates.items():
            self.players[pid].update(fields)
            self.updates.append((pid, dict(fields)))

    def move_requests(self, season):
        return [dict(r) for _, r in sorted(self.moves.items()) if r["season"] == season]

    def put_transfer_offers(self, rows):
        for r in rows:
            self.transfer_offers.setdefault((r["player_id"], r["season"], r["team"]), dict(r, status="offered"))

    def update_move_requests(self, updates):
        for rid, fields in updates.items():
            if self.moves.get(rid, {}).get("status") in MOVE_OPEN:
                self.moves[rid].update(fields)


class RestGateway(FansRest):
    def __init__(self, rest):
        self.rest = rest

    def settings(self):
        return {r["key"]: r["value"] for r in self.rest.select("cv2_settings")}

    def set_setting(self, key, value):
        self.rest.insert("cv2_settings", {"key": key, "value": value, "updated_at": now_iso()}, conflict="key")

    def live_players(self):
        rows = self.rest.select("cv2_players", extra={"status": in_list(LIVE)}, order="created_at.asc")
        if not rows:
            return []
        ids = [r["id"] for r in rows]
        nodes, deals = {}, {}
        for n in self.rest.select("cv2_player_nodes", columns="player_id,node_id", extra={"player_id": in_list(ids)}):
            nodes.setdefault(n["player_id"], []).append(n["node_id"])
        for d in self.rest.select("cv2_choice_card_deals", columns="id,player_id,card_id,dealt_sim_id,deadline_seq,answer,resolved",
                                  match={"resolved": "false"}, extra={"player_id": in_list(ids)}):
            deals.setdefault(d["player_id"], []).append(d)
        return [dict(r, nodes=sorted(nodes.get(r["id"], [])), deals=deals.get(r["id"], [])) for r in rows]

    def week(self, sim_id):
        return {w["player_id"]: w for w in self.rest.select("cv2_player_week", match={"sim_id": sim_id})}

    def begin_sim(self, kind, season, number, started_at=None):
        open_sims = self.rest.select("cv2_sims", extra={"status": in_list(("scheduled", "running"))}, order="id.asc")
        running = next((s for s in open_sims if s["status"] == "running" and (s["season"], s["number"], s["kind"]) == (season, number, kind)), None)
        scheduled = next((s for s in open_sims if s["status"] == "scheduled"), None)
        fields = {"status": "running", "kind": kind, "season": season, "number": number, "started_at": started_at or now_iso()}
        if running:
            return running["id"]
        if scheduled:
            self.rest.patch("cv2_sims", {"id": scheduled["id"]}, fields)
            return scheduled["id"]
        return self.rest.insert("cv2_sims", fields, returning=True)[0]["id"]

    def finish_sim(self, sim_id, status, summary):
        self.rest.patch("cv2_sims", {"id": sim_id}, {"status": status, "summary": summary, "finished_at": now_iso()})

    def schedule_sim(self, kind, season, number, scheduled_at, seq=None):
        waiting = self.rest.select("cv2_sims", match={"status": "scheduled"}, order="id.asc", limit=1)
        if waiting:
            self.rest.patch("cv2_sims", {"id": waiting[0]["id"]}, {"seq": seq})
            return waiting[0]["id"]
        row = {"status": "scheduled", "kind": kind, "season": season, "number": number, "scheduled_at": scheduled_at,
               "seq": seq}
        return self.rest.insert("cv2_sims", row, returning=True)[0]["id"]

    def add_ledger(self, sim_id, entries):
        added = 0
        for e in entries:
            balance = self.rest.rpc("cv2_ledger_once", {"pid": e["player_id"], "delta": e["delta"], "why": e["reason"],
                                                       "reference": e["key"], "for_sim": sim_id})
            added += balance is not None
        return added

    def put_challenge_offers(self, sim_id, rows):
        self.rest.insert("cv2_challenge_offers", [dict(r, sim_id=sim_id) for r in rows],
                         conflict="sim_id,player_id,challenge_id", ignore=True)

    def put_challenge_results(self, sim_id, rows):
        self.rest.insert("cv2_challenge_results", [dict(r, sim_id=sim_id) for r in rows],
                         conflict="sim_id,player_id,challenge_id")

    def put_deals(self, rows):
        self.rest.insert("cv2_choice_card_deals", rows, conflict="player_id,card_id,dealt_sim_id", ignore=True)
        ids = {}
        for sim_id in {r["dealt_sim_id"] for r in rows}:
            for d in self.rest.select("cv2_choice_card_deals", columns="id,player_id,card_id", match={"dealt_sim_id": sim_id}):
                ids[(d["player_id"], d["card_id"])] = d["id"]
        return ids

    def resolve_deals(self, rows):
        for r in rows:
            self.rest.patch("cv2_choice_card_deals", {"id": r["id"]},
                            {"resolved": True, "resolved_at": now_iso(), "result": r["result"]})

    def put_college_offers(self, rows):
        self.rest.insert("cv2_college_offers", rows, conflict="player_id,team,sim_id", ignore=True)

    def put_contract_offers(self, rows):
        self.rest.insert("cv2_contract_offers", rows, conflict="player_id,season,team", ignore=True)

    def put_draft(self, season, level, board, picks):
        self.rest.insert("cv2_draft_board", [dict(b, season=season, level=level) for b in board], conflict="season,level,rank")
        self.rest.insert("cv2_draft_picks", [dict(p, season=season, level=level) for p in picks], conflict="season,level,round,pick")

    def add_news(self, rows):
        for r in rows:
            self.rest.rpc("cv2_news_once", {"news_key": r["key"], "news_kind": r["kind"], "head": r["headline"],
                                            "pid": r.get("player_id"), "extra": r.get("data", {}), "for_sim": r.get("sim_id")})

    def update_players(self, updates):
        for pid, fields in updates.items():
            self.rest.patch("cv2_players", {"id": pid}, fields)

    def move_requests(self, season):
        return self.rest.select("cv2_move_requests", match={"season": season}, order="id.asc")

    def put_transfer_offers(self, rows):
        self.rest.insert("cv2_transfer_offers", rows, conflict="player_id,season,team", ignore=True)

    def update_move_requests(self, updates):
        for rid, fields in updates.items():
            self.rest.patch("cv2_move_requests", {"id": rid}, fields, extra={"status": in_list(MOVE_OPEN)})
