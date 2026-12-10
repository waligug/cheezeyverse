"""Undoes the game's AI: friends and reserve seats it cut go back, the signings that took their places go."""
from __future__ import annotations

import contextlib

from ..codec import CodecError, LeagueDat, POTENTIALS, RATINGS, rehearsed_writes
from ..codec.guards import depth_writes_allowed
from .bootstrap import is_reserve, seat_record
from .friends import friends_of
from .hub import get_hub
from .teams import team_rows

ROSTER_MAX = 15
FLOOR_RATING, FLOOR_POTENTIAL = 2, 5
LEAVE_ALONE = {"3pUsage", "Fouling", "Stamina"}


def skill(player):
    return max(player.values[k] for k in RATINGS if k not in LEAVE_ALONE)


class RosterGuard:
    def __init__(self, config, hub=None):
        self.config = config
        self._hub = hub
        self.rows = team_rows(config.repo)
        self.roster_max = ROSTER_MAX

    @property
    def hub(self):
        return self._hub or get_hub(self.config)

    def _rehearsed(self):
        return rehearsed_writes() if self.config.rehearsed_depth else contextlib.nullcontext()

    def protect(self, save_dir, league, when="after", before_write=None):
        path = save_dir / "league.dat"
        report = {"league": league, "when": when, "restored": [], "released": [], "reseated": [], "moved": [],
                  "defanged": 0, "failed": []}
        if not path.exists():
            return report
        uni = self.hub.uni
        ids = [t["id"] for t in self.rows[league]]
        with self._rehearsed():
            work = Pass(LeagueDat.open(path), uni, league, ids, report, self.roster_max)
            work.run()
            if work.dirty:
                if before_write:
                    before_write()
                work.lg.save()
        work.rebuild()
        uni.setdefault("guard_log", {})[league] = {k: v for k, v in report.items() if k != "failed"}
        self.hub.save()
        return report


class Pass:
    def __init__(self, lg, uni, league, ids, report, roster_max=ROSTER_MAX):
        self.lg, self.uni, self.league, self.ids, self.report = lg, uni, league, ids, report
        self.roster_max = roster_max
        self.number = {tid: i + 1 for i, tid in enumerate(ids)}
        self.structural = depth_writes_allowed(lg)
        self.baseline = {tid: set(v) for tid, v in uni.get("rosters", {}).get(league, {}).items()}
        self.friends = [f for f in friends_of(uni) if (f.get("save") or {}).get("league") == league]
        self.dirty = False

    def friend_ids(self):
        return {f["save"].get("fid") for f in self.friends}

    def find(self, fid, name, dob=None):
        player = self.lg.by_id.get(fid)
        if player is not None and player.name == name:
            return player
        hits = [p for p in self.lg.players if p.name == name and (dob is None or p.dob == dob)]
        return hits[0] if len(hits) == 1 else None

    def roster(self, team):
        return [p for p in self.lg.players if p.team == team]

    def run(self):
        for friend in self.friends:
            try:
                self.restore_friend(friend)
            except CodecError as exc:
                self.fail(friend, str(exc))
        if self.structural:
            self.restore_seats()
            self.defang()

    def fail(self, friend, error):
        self.report["failed"].append({"player_id": friend["id"], "name": friend["name"],
                                      "error": f"{friend['name']} is off his {self.league} roster: {error}"})

    def restore_friend(self, friend):
        save = friend["save"]
        me = self.find(save.get("fid"), save.get("name") or friend["name"], save.get("dob"))
        if me is None:
            raise CodecError("his record is gone from the save")
        if save.get("fid") != me.id:
            self.set_fid(friend, me.id)
        team = self.number[save["team"]]
        if me.team == team:
            return
        self.dirty = True
        if self.structural and me.id_source != "inferred":
            if me.team >= 1:
                self.lg.release(me)
            self.make_room(team)
            self.lg.sign(self.lg.by_id[me.id], team)
            self.report["restored"].append(friend["name"])
        else:
            self.transplant(friend, me, team)

    def transplant(self, friend, me, team):
        claimed = self.friend_ids()
        seats = [p for p in self.roster(team) if is_reserve(p) and p.id not in claimed]
        others = [p for p in self.roster(team) if p.id not in claimed and not is_reserve(p)]
        target = seats[0] if seats else min(others, key=lambda p: (skill(p), p.id), default=None)
        if target is None:
            raise CodecError("his team has nobody to trade places with")
        if not seats:
            self.report["moved"].append({"name": target.name, "team": self.ids[team - 1], "for": friend["name"]})
        new_id = target.id
        self.lg.swap_identity(me, target)
        self.lg.set(self.lg.by_id[new_id], "Inactive", 0)
        self.set_fid(friend, new_id)
        self.report["restored"].append(friend["name"])

    def set_fid(self, friend, fid):
        friend["save"]["fid"] = fid
        friend["save"]["slot"] = dict(friend["save"]["slot"], fid=fid)
        if friend.get("slot") and friend["slot"].get("league") == self.league:
            friend["slot"]["fid"] = fid

    def intruders(self, team):
        tid = self.ids[team - 1]
        if tid not in self.baseline:
            return []
        claimed = self.friend_ids()
        fresh = [p for p in self.roster(team) if p.id not in self.baseline[tid] and p.id not in claimed and not is_reserve(p)]
        return sorted(fresh, key=lambda p: (-skill(p), p.id))

    def make_room(self, team):
        intruders = self.intruders(team)
        if intruders:
            self.report["released"].append(intruders[0].name)
            self.lg.release(intruders[0])
        elif len(self.roster(team)) >= self.roster_max:
            raise CodecError(f"team {self.ids[team - 1]} is full and nobody new is on it to let go")

    def restore_seats(self):
        for tid, slots in self.uni.get("slots", {}).get(self.league, {}).items():
            team = self.number[tid]
            for slot in slots:
                if slot["claimed_by"] or slot.get("fid") is None:
                    continue
                seat = self.find(slot["fid"], slot["name"], slot["dob"])
                if seat is None or seat.team == team or seat.id_source == "inferred":
                    continue
                self.dirty = True
                try:
                    if seat.team >= 1:
                        self.lg.release(seat)
                    self.make_room(team)
                    self.lg.sign(self.lg.by_id[slot["fid"]], team, minutes=False)
                except CodecError:
                    continue
                self.report["reseated"].append(slot["name"])

    def defang(self):
        keep = self.friend_ids() | {s.get("fid") for t in self.uni.get("slots", {}).get(self.league, {}).values() for s in t}
        for p in self.lg.players:
            if p.team != -1 or p.id in keep or is_reserve(p):
                continue
            touched = False
            for name in RATINGS:
                if name not in LEAVE_ALONE and p.values[name] > FLOOR_RATING:
                    self.lg.set(p, name, FLOOR_RATING)
                    touched = True
            for name in POTENTIALS:
                if p.values[name] > FLOOR_POTENTIAL:
                    self.lg.set(p, name, FLOOR_POTENTIAL)
                    touched = True
            self.report["defanged"] += touched
            self.dirty = self.dirty or touched

    def rebuild(self):
        by_fid = {f["save"].get("fid"): f for f in self.friends}
        claims = {s.get("fid"): s["claimed_by"] for t in self.uni.get("slots", {}).get(self.league, {}).values()
                  for s in t if s.get("claimed_by")}
        players = self.uni["players"]
        slots = {tid: [] for tid in self.ids}
        rosters = {tid: [] for tid in self.ids}
        for p in self.lg.players:
            if not 1 <= p.team <= len(self.ids):
                continue
            tid = self.ids[p.team - 1]
            rosters[tid].append(p.id)
            friend = by_fid.get(p.id)
            if friend:
                slots[tid].append(dict(friend["save"]["slot"], fid=p.id, team=tid, claimed_by=friend["id"]))
            elif is_reserve(p):
                seat = seat_record(p)
                owner = players.get(claims.get(p.id)) or {}
                if (owner.get("slot") or {}).get("fid") == p.id and owner.get("status") in ("active", "pending"):
                    seat["claimed_by"] = owner["id"]
                slots[tid].append(seat)
        self.uni["slots"][self.league] = slots
        self.uni.setdefault("rosters", {})[self.league] = {tid: sorted(v) for tid, v in rosters.items()}
