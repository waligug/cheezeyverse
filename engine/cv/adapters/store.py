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
        changes = fr.changes_for(hub.uni, league)
        for change in changes:
            hub.uni["outbox"][change.id] = {"kind": change.kind, "payload": change.payload}
        hub.save()
        return changes

    def mark_applied(self, league, change_ids):
        uni = self.hub.uni
        for cid in change_ids:
            entry = uni["outbox"].pop(cid, None)
            if entry:
                fr.finish_change(uni, entry["kind"], entry["payload"])
        self.hub.save()
