"""First ZenGM run: no reserve seats existed yet when new friends were seated (seats were only made when a league's
save was prepared, later in the run), so every friend bounced with "every prep team is out of reserve seats"."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.adapters import friends as fr  # noqa: E402
from cv.zengm.game import SEATS, ensure_seats  # noqa: E402


class FakeHub:
    def __init__(self, engine):
        self.config = SimpleNamespace(engine=engine, repo=Path(__file__).resolve().parents[2])
        self.uni = {"db": {}, "deals": {}, "offers": {}, "contract_offers": {}, "planned": {"key": "s1"},
                    "teams": {t: {"id": t, "name": t, "league": "prep"} for t in ("PA", "PB")},
                    "slots": {"prep": {"PA": [], "PB": []}},
                    "players": {f"p_{n}": {"id": f"p_{n}", "name": f"Friend {n}", "friend": True, "status": "pending"}
                                for n in range(3)}}
        self.gateway = SimpleNamespace(live_players=lambda: [], week=lambda _id: {})
        self.events = SimpleNamespace(emit=lambda *a, **k: self.alerts.append(a))
        self.alerts, self.saves = [], 0

    def save(self):
        self.saves += 1


def main():
    hub = FakeHub("zengm")
    fr.pull_friends(hub)
    assert hub.alerts == [], hub.alerts
    placed = [p for p in hub.uni["players"].values() if p["status"] == "active"]
    assert len(placed) == 3 and all(p["level"] == "prep" and p["slot"]["league"] == "prep" for p in placed)
    assert {len(s) for s in hub.uni["slots"]["prep"].values()} == {SEATS}
    assert ensure_seats(hub, "prep"), "claimed seats are replaced so every team keeps open ones"
    assert {sum(not s["claimed_by"] for s in team) for team in hub.uni["slots"]["prep"].values()} == {SEATS}
    assert not ensure_seats(hub, "prep"), "nothing to add once every team has its open seats"

    old = FakeHub("fbpb3")
    fr.pull_friends(old)
    assert len(old.alerts) == 3, "FBPB3 seats come from its saves, not from here"
    print("ok test_zengm_first_seats")


if __name__ == "__main__":
    main()
