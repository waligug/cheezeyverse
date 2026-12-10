"""With ZenGM the universe is the save: a pending change is already true once the universe says so."""
from __future__ import annotations

from ..runner.protocols import ApplyResult


class UniWriter:
    def __init__(self, config):
        self.config = config

    def apply(self, save_dir, league, changes):
        return ApplyResult([c.id for c in changes], {})
