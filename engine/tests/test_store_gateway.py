import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gateway_contract  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402
from cv.store import rows  # noqa: E402


def test_memory_gateway_contract():
    gw = MemoryGateway([{"id": "a", "status": "active", "points": 5}, {"id": "b", "status": "pending", "points": 5}])
    counts = {"cv2_point_ledger": lambda: len(gw.ledger), "cv2_challenge_offers": lambda: len(gw.offers),
              "cv2_challenge_results": lambda: len(gw.results), "cv2_choice_card_deals": lambda: len(gw.deals),
              "cv2_college_offers": lambda: len(gw.college), "cv2_news": lambda: len(gw.news),
              "cv2_draft_picks": lambda: len(gw.draft[(1, "prep")]["picks"]), "cv2_draft_board": lambda: len(gw.draft[(1, "prep")]["board"])}
    failures = []
    gateway_contract.run(gw, lambda name, ok, extra="": failures.append(name) if not ok else None,
                         lambda table: counts[table](), ["a", "b"])
    assert not failures, failures


def test_rows_mapping():
    row = {"id": "12345678-aaaa", "first_name": "Ann", "last_name": "Lee", "position": "PG", "height_in": 70, "weight": 160,
           "jersey": 3, "ratings": {"JumpShot": 60, "3pUsage": 20}, "points": 4}
    friend = rows.friend_from_row(row)
    assert friend["id"] == "p_12345678" and friend["tendencies"]["3pUsage"] == 20 and "3pUsage" not in friend["ratings"]
    synced = rows.sync_from_row(friend, {"points": 9, "nodes": ["n1"], "sliders": {"threes": 1}}, {"training_focus": "shooting", "sliders": {"threes": -1}})
    assert synced["points"] == 9 and synced["sliders"]["threes"] == -1 and synced["week"]["focus"] == "shooting"
    update = rows.player_update(synced)
    assert update["ratings"]["3pUsage"] == 20 and update["level"] == "prep"
    result = {"challenge": "c", "passed": True, "progress": 4, "target": 3}
    assert rows.challenge_result_row(friend, result, "easy", 5)["points"] == 5


def test_row_columns_the_site_reads():
    row = {"id": "12345678-aaaa", "first_name": "Ann", "last_name": "Lee", "position": "PG", "height_in": 70, "weight": 160,
           "jersey": 3, "ratings": {"JumpShot": 60}, "declare_early": True, "declare_sim_id": 7}
    friend = rows.friend_from_row(row)
    rows.sync_from_row(friend, row, None, claimed_sim=7)
    friend.update(level="college", last_focus="shooting")
    update = rows.player_update(friend)
    assert update["public_id"] == "p_12345678" and update["last_focus"] == "shooting"
    assert update["ratings_prev"] == update["ratings"] and friend["declare_early"] is True
    friend["ratings_last"] = rows.player_ratings(friend)
    friend["ratings"]["JumpShot"] = 62
    update = rows.player_update(friend)
    assert update["ratings_prev"]["JumpShot"] == 60 and update["ratings"]["JumpShot"] == 62


if __name__ == "__main__":
    test_memory_gateway_contract()
    test_rows_mapping()
    test_row_columns_the_site_reads()
    print("ok test_store_gateway")
