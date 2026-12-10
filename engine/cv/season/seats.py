from .generate import overall


class SeatError(Exception):
    pass


def season_of(uni):
    return uni["calendar"]["season"]


def league_teams(uni, league):
    return sorted(t for t, team in uni["teams"].items() if team["league"] == league)


def win_pct(team):
    games = team.get("wins", 0) + team.get("losses", 0)
    return team.get("wins", 0) / games if games else 0.5


def seat_room(uni):
    """Free reserve seats per team in the saves once this offseason's moves land; None when there are no saves."""
    if not any(slots for teams in uni.get("slots", {}).values() for slots in teams.values()):
        return None
    room, claims = {}, {}
    for teams in uni["slots"].values():
        for tid, slots in teams.items():
            room[tid] = 0
            for s in slots:
                if s["claimed_by"]:
                    claims.setdefault(s["claimed_by"], set()).add(tid)
                else:
                    room[tid] += 1
    friends = {pid: p for pid, p in uni["players"].items() if p.get("friend")}
    for pid, tids in claims.items():
        p = friends.get(pid) or {}
        for tid in tids:
            if not (p.get("status") == "active" and p.get("team") == tid):
                room[tid] += 1
    for pid, p in friends.items():
        tid = p.get("team")
        if p.get("status") == "active" and tid in room and tid not in claims.get(pid, ()):
            room[tid] -= 1
    return room


class Seats:
    def __init__(self, uni, cfg):
        self.uni, self.cfg = uni, cfg
        self.rosters = {tid: [] for tid in uni["teams"]}
        for pid in sorted(uni["players"]):
            p = uni["players"][pid]
            if p["status"] == "active" and p.get("team") in self.rosters:
                self.rosters[p["team"]].append(p)
        self.room = seat_room(uni)

    def has_real_seat(self, tid):
        return self.room is None or self.room.get(tid, 0) > 0

    def count(self, tid):
        return len(self.rosters[tid])

    def free_for_ai(self, tid):
        return self.cfg.roster_cap - self.cfg.spare_target - self.count(tid)

    def place(self, player, tid):
        if player.get("team"):
            self.release(player, player["status"])
        if player.get("friend") and self.room is not None and tid in self.room:
            self.room[tid] -= 1
        player["team"] = tid
        player["status"] = "active"
        player["level"] = self.uni["teams"][tid]["league"]
        self.rosters[tid].append(player)

    def release(self, player, status="fa"):
        tid = player.get("team")
        if player.get("friend") and self.room is not None and tid in self.room:
            self.room[tid] += 1
        if tid in self.rosters and player in self.rosters[tid]:
            self.rosters[tid].remove(player)
        player["team"] = None
        player["status"] = status

    def _worst_ai(self, tid, protect=()):
        pool = [p for p in self.rosters[tid] if not p["friend"] and p["id"] not in protect]
        return min(pool, key=lambda p: (overall(p), p["id"])) if pool else None

    def make_room(self, tid, limit):
        while self.count(tid) >= limit:
            victim = self._worst_ai(tid)
            if victim is None:
                raise SeatError(f"{tid} has no seat and no AI player to waive")
            self.release(victim, "fa")

    def room_for_friend(self, tid):
        self.make_room(tid, self.cfg.roster_cap)

    def trim_to_spare(self, tid):
        self.make_room(tid, self.cfg.roster_cap - self.cfg.spare_target + 1)

    def friends_on(self, tid):
        return sum(1 for p in self.rosters[tid] if p["friend"])
