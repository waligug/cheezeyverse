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


class Seats:
    def __init__(self, uni, cfg):
        self.uni, self.cfg = uni, cfg
        self.rosters = {tid: [] for tid in uni["teams"]}
        for pid in sorted(uni["players"]):
            p = uni["players"][pid]
            if p["status"] == "active" and p.get("team") in self.rosters:
                self.rosters[p["team"]].append(p)

    def count(self, tid):
        return len(self.rosters[tid])

    def free_for_ai(self, tid):
        return self.cfg.roster_cap - self.cfg.spare_target - self.count(tid)

    def place(self, player, tid):
        if player.get("team"):
            self.release(player, player["status"])
        player["team"] = tid
        player["status"] = "active"
        player["level"] = self.uni["teams"][tid]["league"]
        self.rosters[tid].append(player)

    def release(self, player, status="fa"):
        tid = player.get("team")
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
