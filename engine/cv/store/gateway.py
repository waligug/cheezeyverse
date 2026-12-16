"""The user-facing cv2_* tables: RestGateway over PostgREST, MemoryGateway for tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .fans_gateway import FansMemory, FansRest
from .rest import in_list

LIVE = ("pending", "active")
MOVE_OPEN = ("open", "offered")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ClaimRefused(RuntimeError):
    """The sim the engine planned is already done, or its row was taken by another run: nothing was claimed."""


class NotDue(ClaimRefused):
    """The database says the row's time has not come (cv2_claim_sim not_due): nothing was claimed."""


CODES = ("not_due", "changed", "not_scheduled", "other_running", "not_owner", "not_running", "bad_next", "bad_status")
WINDOW = timedelta(hours=6)


def refused(code, text):
    return (NotDue if code == "not_due" else ClaimRefused)(f"{code}: {text}")


def _at(value):
    return datetime.fromisoformat(value) if isinstance(value, str) else value


def ident(row):
    return row.get("kind"), row.get("season"), row.get("number")


def claim_check(rows, kind, season, number, claimer=None, seq=None):
    """From this sim's rows and every running row: the id of the row running this sim for this run and seq (ours to
    resume), else None. Refuses a done one, and any running set that is not exactly that one row."""
    done = [r["id"] for r in rows if r["status"] == "done" and ident(r) == (kind, season, number)]
    if done:
        raise ClaimRefused(f"{kind} {number} of {season} is already done (sim {done[0]}); the engine's plan is stale")
    running = [r for r in rows if r["status"] == "running"]
    ours = [r for r in running if ident(r) == (kind, season, number)
            and (claimer is None or (r.get("summary") or {}).get("run") == claimer)
            and (None in (seq, r.get("seq")) or r.get("seq") == seq)]
    if running and (len(running) > 1 or not ours):
        raise refused("other_running", f"sims {[r['id'] for r in running]} are running and not ({kind} {number} of "
                                       f"{season}, seq {seq}) for this run; nothing was claimed")
    return ours[0]["id"] if ours else None


def half_claimed(rows, kind, season, number, claimer, seq, seqs):
    """A claim of a null-seq row that stopped before its seq was written: the only running row, this sim, carrying
    this run's unique token, whose seq is exactly the database's fill (the highest other seq plus one) and not the
    runner's. Any other seq is someone's change and is refused elsewhere. Returns its id to finish the repair."""
    running = [r for r in rows if r["status"] == "running"]
    if not claimer or seq is None or len(running) != 1:
        return None
    r = running[0]
    fill = max([x["seq"] for x in seqs if x["id"] != r["id"] and x.get("seq") is not None] or [0]) + 1
    mine = ident(r) == (kind, season, number) and (r.get("summary") or {}).get("run") == claimer
    return r["id"] if mine and r.get("seq") == fill != seq else None


def scheduled_for(row, kind, season, number, seq=None):
    """The scheduled row must be this very sim (and seq, when both know it): another sim's row is never renamed or reused."""
    if row is not None and (ident(row) != (kind, season, number)
                            or None not in (seq, row.get("seq")) and row.get("seq") != seq):
        raise ClaimRefused(f"the scheduled sim {row['id']} is {row.get('kind')} {row.get('number')} of {row.get('season')} "
                           f"(seq {row.get('seq')}), not {kind} {number} of {season} (seq {seq}); "
                           "nothing was claimed or scheduled")
    return row


def same_seq(row, seq):
    """A scheduled row that already has a different seq is another week: never overwritten."""
    if None not in (row.get("seq"), seq) and row["seq"] != seq:
        raise refused("changed", f"sim {row['id']} is scheduled as seq {row['seq']}, not {seq}")


def waiting_sim(rows, kind, season, number):
    """The scheduled row for this sim, or None; a scheduled row for another sim refuses."""
    rows = [r for r in rows if r.get("status") == "scheduled"]
    exact = [r for r in rows if ident(r) == (kind, season, number)]
    return exact[0] if exact else scheduled_for(rows[0], kind, season, number) if rows else None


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

    _claimer, _expect, _force = None, None, False
    clock = None  # the database's clock; None skips the time checks (no time is known)

    def claim_as(self, run_id, force=False):
        self._claimer, self._force = run_id, force

    def expect(self, row):
        """The scheduled row the due decision was made on: the claim takes exactly that row, unchanged."""
        self._expect = dict(row) if row else None

    def begin_sim(self, kind, season, number, started_at=None, seq=None):
        rows = [dict(s, id=sid) for sid, s in sorted(self.sims.items())]
        half = half_claimed(rows, kind, season, number, self._claimer, seq, rows)
        if half is not None:
            self.sims[half]["seq"] = seq
            return half
        running = claim_check(rows, kind, season, number, self._claimer, seq)
        if running:
            return running
        target = self._expect or next((r for r in rows if r["status"] == "scheduled"), None)
        if target is None:
            if rows:
                raise refused("not_scheduled", f"no sim is scheduled for {kind} {number} of {season}; nothing was claimed")
            sid = self._new_sim(kind=kind, season=season, number=number, scheduled_at=None, seq=seq)
            self.sims[sid].update(status="running", started_at=started_at or now_iso(), summary={"run": self._claimer})
            return sid
        sent = seq if target.get("seq") is not None else None  # a row scheduled without a seq is claimed as it is
        self.claim_sim(target["id"], season, kind, number, sent, target.get("scheduled_at"), self._claimer, force=self._force)
        if sent is None and seq is not None:
            self.sims[target["id"]]["seq"] = seq  # then given its seq, right after the claim
        self._expect = None
        return target["id"]

    def sim_rows(self, kind, season, number):
        return [dict(s, id=sid) for sid, s in sorted(self.sims.items()) if ident(s) == (kind, season, number)]

    def running_rows(self):
        return [dict(s, id=sid) for sid, s in sorted(self.sims.items()) if s["status"] == "running"]

    def claim_sim(self, sim_id, season, kind, number, seq, scheduled_at, run, early_seconds=300, force=False):
        """cv2_claim_sim: that very row, unchanged, scheduled, nothing else running, and due by the database clock."""
        row = self.sims.get(sim_id)
        if not row or row["status"] != "scheduled":
            raise refused("not_scheduled", f"sim {sim_id} is not scheduled")
        if ident(row) != (kind, season, number) or row.get("seq") != seq or row.get("scheduled_at") != scheduled_at:
            raise refused("changed", f"sim {sim_id} is not {kind} {number} of {season} seq {seq} at {scheduled_at}")
        if any(s["status"] == "running" for s in self.sims.values()):
            raise refused("other_running", "another sim is running")
        if not force and self.clock and scheduled_at and self.clock() < _at(scheduled_at) - timedelta(seconds=early_seconds):
            raise refused("not_due", f"sim {sim_id} is due at {scheduled_at}")
        row.update(status="running", started_at=now_iso(), summary={"run": run})
        return dict(row, id=sim_id)

    def finish_sim(self, sim_id, status, summary, next_at=None, next_id=None):
        """cv2_finish_sim: only a running row this run owns; a next row with under six hours left moves to next_at.
        With next_id the one scheduled row must be that row (a null time is set to next_at), else bad_next."""
        if status not in ("done", "failed"):
            raise refused("bad_status", f"{status} is not done or failed")
        row = self.sims.get(sim_id)
        if not row or row["status"] != "running":
            raise refused("not_running", f"sim {sim_id} is {row and row['status']}")
        if self._claimer and (row.get("summary") or {}).get("run") != self._claimer:
            raise refused("not_owner", f"sim {sim_id} is running for another run")
        nxt, moved, now = self.next_scheduled(), False, self.clock() if self.clock else None
        if next_id is not None:
            if not nxt or nxt["id"] != next_id:
                raise refused("bad_next", f"the scheduled row is {nxt and nxt['id']}, not the checkpointed {next_id}")
            if not nxt.get("scheduled_at"):
                self.sims[next_id]["scheduled_at"], moved = next_at, True
                nxt = self.next_scheduled()
        if nxt and now and next_at and nxt.get("scheduled_at") and _at(nxt["scheduled_at"]) - now < WINDOW:
            if _at(next_at) - now < WINDOW:
                raise refused("bad_next", f"{next_at} leaves under six hours")
            self.sims[nxt["id"]]["scheduled_at"], moved = next_at, True
        row.update(status=status, summary=dict(summary, run=(row.get("summary") or {}).get("run")), finished_at=now_iso())
        nxt = self.next_scheduled()
        return {"finished": True, "next_id": nxt and nxt["id"], "next_at": nxt and nxt.get("scheduled_at"), "moved": moved}

    def next_scheduled(self):
        return next((dict(s, id=sid) for sid, s in sorted(self.sims.items()) if s["status"] == "scheduled"), None)

    def sim_row(self, sim_id):
        return dict(self.sims[sim_id]) if sim_id in self.sims else None

    def schedule_sim(self, kind, season, number, scheduled_at, seq=None):
        found = waiting_sim([dict(s, id=sid) for sid, s in sorted(self.sims.items())], kind, season, number)
        if found is None:
            return self._new_sim(kind=kind, season=season, number=number, scheduled_at=scheduled_at, seq=seq)
        same_seq(found, seq)
        self.sims[found["id"]]["seq"] = seq
        return found["id"]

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
            if r["id"] in self.deals:
                self.deals[r["id"]].update(resolved=True, result=r["result"])
        return {r["id"] for r in rows if r["id"] in self.deals}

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
        """The receipts: each written row as it now stands, by id; a row that is not there has none."""
        for pid, fields in updates.items():
            if pid in self.players:
                self.players[pid].update(fields)
                self.updates.append((pid, dict(fields)))
        return {pid: dict(self.players[pid]) for pid in updates if pid in self.players}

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

    _claimer, _expect, _force = None, None, False  # see MemoryGateway

    def claim_as(self, run_id, force=False):
        self._claimer, self._force = run_id, force

    def expect(self, row):
        self._expect = dict(row) if row else None

    def _sims(self, kind, season, number):
        rows = self.rest.select("cv2_sims", match={"season": season, "kind": kind, "number": number}, order="id.asc")
        seen = {r["id"] for r in rows}
        return rows + [r for r in self.rest.select("cv2_sims", match={"status": "running"}, order="id.asc")
                       if r["id"] not in seen]

    def _rpc(self, name, args):
        """The claim and the finish are single database statements; an old database without them fails closed."""
        try:
            return self.rest.rpc(name, args)
        except Exception as exc:
            text = str(exc)
            code = next((c for c in CODES if c in text), None)
            if code:
                raise refused(code, text[:300]) from exc
            if "PGRST202" in text or " 404" in text:
                raise ClaimRefused(f"the database has no {name}; apply the migration before running ({text[:200]})") from exc
            raise

    def begin_sim(self, kind, season, number, started_at=None, seq=None):
        """Claims, in one database statement (cv2_claim_sim), exactly the row the due decision read: same id, sim,
        seq and time, still scheduled, nothing else running, due by the database clock. An empty table takes an insert."""
        rows = self._sims(kind, season, number)
        half = half_claimed(rows, kind, season, number, self._claimer, seq, self.rest.select("cv2_sims", columns="id,seq"))
        if half is not None:
            self.rest.patch("cv2_sims", {"id": half, "status": "running"}, {"seq": seq})
            return half
        running = claim_check(rows, kind, season, number, self._claimer, seq)
        if running:
            return running
        target = self._expect or next(iter(self.rest.select("cv2_sims", match={"status": "scheduled"},
                                                            order="id.asc", limit=1)), None)
        if target is None:
            if self.rest.select("cv2_sims", columns="id", limit=1):
                raise refused("not_scheduled", f"no sim is scheduled for {kind} {number} of {season}; nothing was claimed")
            first = {"status": "running", "started_at": started_at or now_iso(), "summary": {"run": self._claimer},
                     "kind": kind, "season": season, "number": number, **({"seq": seq} if seq is not None else {})}
            return self.rest.insert("cv2_sims", first, returning=True)[0]["id"]
        sent = seq if target.get("seq") is not None else None  # a row scheduled without a seq is claimed as it is
        self._rpc("cv2_claim_sim", {"p_id": target["id"], "p_season": season, "p_kind": kind, "p_number": number,
                                    "p_seq": sent, "p_scheduled_at": target.get("scheduled_at"), "p_run": self._claimer,
                                    "p_force": bool(self._force)})
        if sent is None and seq is not None and (self.sim_row(target["id"]) or {}).get("seq") != seq:
            self.rest.patch("cv2_sims", {"id": target["id"], "status": "running"}, {"seq": seq})  # unless the fill matches
        self._expect = None
        return target["id"]

    def sim_rows(self, kind, season, number):
        return self.rest.select("cv2_sims", match={"season": season, "kind": kind, "number": number}, order="id.asc")

    def running_rows(self):
        return self.rest.select("cv2_sims", match={"status": "running"}, order="id.asc")

    def finish_sim(self, sim_id, status, summary, next_at=None, next_id=None):
        """cv2_finish_sim: {finished, next_id, next_at, moved}; raises not_owner, not_running or bad_next."""
        return self._rpc("cv2_finish_sim", {"p_id": sim_id, "p_run": self._claimer, "p_status": status,
                                            "p_summary": summary, "p_next_at": next_at, "p_next_id": next_id})

    def next_scheduled(self):
        found = self.rest.select("cv2_sims", match={"status": "scheduled"}, order="id.asc", limit=1)
        return found[0] if found else None

    def sim_row(self, sim_id):
        found = self.rest.select("cv2_sims", match={"id": sim_id}, limit=1)
        return found[0] if found else None

    def schedule_sim(self, kind, season, number, scheduled_at, seq=None):
        """Safe to repeat: an existing scheduled row is reused, and an insert whose reply was lost is found again."""
        waiting = lambda: waiting_sim(self.rest.select("cv2_sims", match={"status": "scheduled"}, order="id.asc"),
                                      kind, season, number)
        found = waiting()
        if found is None:
            row = {"status": "scheduled", "kind": kind, "season": season, "number": number,
                   "scheduled_at": scheduled_at, "seq": seq}
            try:
                return self.rest.insert("cv2_sims", row, returning=True)[0]["id"]
            except Exception:
                found = waiting()
                if found is None:
                    raise
        same_seq(found, seq)
        if found.get("seq") != seq:
            self.rest.patch("cv2_sims", {"id": found["id"], "status": "scheduled"}, {"seq": seq})
        return found["id"]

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
        done = set()
        for r in rows:
            done |= {d["id"] for d in self.rest.patch("cv2_choice_card_deals", {"id": r["id"]},
                                                      {"resolved": True, "resolved_at": now_iso(), "result": r["result"]}) or []
                     if d.get("resolved")}
        return done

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
        got = {}
        for pid, fields in updates.items():
            got.update({r["id"]: r for r in self.rest.patch("cv2_players", {"id": pid}, fields) or [] if r.get("id") == pid})
        return got

    def move_requests(self, season):
        return self.rest.select("cv2_move_requests", match={"season": season}, order="id.asc")

    def put_transfer_offers(self, rows):
        self.rest.insert("cv2_transfer_offers", rows, conflict="player_id,season,team", ignore=True)

    def update_move_requests(self, updates):
        for rid, fields in updates.items():
            self.rest.patch("cv2_move_requests", {"id": rid}, fields, extra={"status": in_list(MOVE_OPEN)})
