"""The runner's Store: what the saves still have to learn, and a record of what they learned."""
from __future__ import annotations

from . import friends as fr
from .hub import get_hub
from .season_begin import ensure_sim_begun


class EngineStore:
    def __init__(self, config):
        self.hub = get_hub(config)

    def pending_changes(self, league):
        hub = self.hub
        if not hub.pulled:
            fr.pull_friends(hub)
            ensure_sim_begun(hub)
        problems = []
        changes = fr.changes_for(hub.uni, league, problems)
        for friend, error in problems:
            fr.alert(hub, f"stuck:{friend['id']}:{league}", friend, error)
        for change in changes:
            hub.uni["outbox"][change.id] = {"kind": change.kind, "payload": change.payload}
        hub.save()
        return changes

    def describe(self, change_id):
        entry = self.hub.uni["outbox"].get(change_id) or {}
        friend = self.hub.uni["players"].get((entry.get("payload") or {}).get("pid")) or {}
        return {"player_id": friend.get("id"), "name": friend.get("name")}

    def mark_applied(self, league, change_ids):
        uni = self.hub.uni
        for cid in change_ids:
            entry = uni["outbox"].pop(cid, None)
            if entry:
                fr.finish_change(uni, entry["kind"], entry["payload"])
        self.hub.save()
