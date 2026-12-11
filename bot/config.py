from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _int(value: str | None, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _ids(value: str | None) -> frozenset[int]:
    return frozenset(_int(p) for p in (value or "").replace(";", ",").split(",") if _int(p))


@dataclass(frozen=True)
class Config:
    token: str = ""
    guild_id: int = 0
    channel_daily: int = 0
    channel_draft: int = 0
    channel_milestones: int = 0
    channel_ops: int = 0
    channel_players: int = 0
    commissioner_id: int = 0
    admin_ids: frozenset[int] = frozenset()
    site_url: str = ""
    web_data: str = ""
    events_dir: str = ""
    templates_dir: str = str(ROOT / "content" / "templates")
    engine_dir: str = str(ROOT / "engine")
    python: str = "python"
    supabase_url: str = ""
    supabase_key: str = ""
    mapping_file: str = ""
    state_file: str = str(ROOT / "bot" / "state" / "state.json")
    draft_pick_seconds: float = 20.0
    poll_seconds: float = 5.0
    new_player_seconds: float = 30.0
    node: str = "node"

    def channel(self, name: str) -> int:
        if name == "players" and not self.channel_players:
            return self.channel_draft  # new players are prospects, so they land with signings and picks
        return getattr(self, f"channel_{name}", 0)

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Config":
        e = os.environ if env is None else env
        g = e.get
        return cls(
            token=g("DISCORD_TOKEN", ""),
            guild_id=_int(g("CV_GUILD_ID")),
            channel_daily=_int(g("CV_CHANNEL_DAILY")),
            channel_draft=_int(g("CV_CHANNEL_DRAFT")),
            channel_milestones=_int(g("CV_CHANNEL_MILESTONES")),
            channel_ops=_int(g("CV_CHANNEL_OPS")),
            channel_players=_int(g("CV_CHANNEL_PLAYERS")),
            commissioner_id=_int(g("CV_COMMISSIONER_ID")),
            admin_ids=_ids(g("CV_ADMIN_IDS")),
            site_url=(g("CV_SITE_URL", "") or "").rstrip("/"),
            web_data=g("CV_WEB_DATA_DIR") or g("CV_WEB_DATA", "") or "",
            events_dir=g("CV_EVENTS_DIR", "") or "",
            templates_dir=g("CV_TEMPLATES_DIR") or str(ROOT / "content" / "templates"),
            engine_dir=g("CV_ENGINE_DIR") or str(ROOT / "engine"),
            python=g("CV_PYTHON", "python") or "python",
            supabase_url=(g("CV_SUPABASE_URL", "") or "").rstrip("/"),
            supabase_key=g("CV_SUPABASE_SERVICE_KEY", "") or "",
            mapping_file=g("CV_MAPPING_FILE", "") or "",
            state_file=g("CV_STATE_FILE") or str(ROOT / "bot" / "state" / "state.json"),
            draft_pick_seconds=float(g("CV_DRAFT_PICK_SECONDS") or 20),
            poll_seconds=float(g("CV_POLL_SECONDS") or 5),
            new_player_seconds=float(g("CV_NEW_PLAYER_SECONDS") or 30),
            node=g("CV_NODE", "node") or "node",
        )


def load() -> Config:
    load_env_file(ROOT / "bot" / ".env")
    load_env_file(ROOT / ".env")
    return Config.from_env()
