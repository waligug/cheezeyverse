from typing import Protocol

TABLES = {
    "state": "cv2_engine_state",
    "journal": "cv2_run_journal",
    "ledger": "cv2_point_ledger",
    "deals": "cv2_choice_card_deals",
    "offers": "cv2_college_offers",
    "picks": "cv2_draft_picks",
}


class Store(Protocol):
    def get(self, kind: str, key: str) -> dict | None: ...

    def put(self, kind: str, key: str, data: dict) -> None: ...

    def insert_new(self, kind: str, key: str, data: dict) -> bool: ...

    def list(self, kind: str, prefix: str = "") -> list[dict]: ...

    def delete(self, kind: str, key: str) -> None: ...
