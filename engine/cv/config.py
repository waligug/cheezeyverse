"""Configuration from environment variables, with an optional repo-root .env (never committed)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

DEFAULT_LEAGUES = (("prep", "CV_Prep"), ("college", "CV_College"), ("pro", "CV_Pro"))
DEFAULT_GAME_DIR = r"C:\Program Files (x86)\GDS\Fast Break Pro Basketball 3"
DEFAULT_DOCS = r"C:\Users\Public\Documents\GDS\Fast Break Pro Basketball 3"


DEFAULT_PRESEASON = {"prep": 14, "college": 14, "pro": 14}
DEFAULT_REGULAR = {"prep": 172, "college": 172, "pro": 172}

ZENGM_ADAPTERS = {
    "save_writer": "cv.zengm.writer:UniWriter",
    "guard": "off",
}

DEFAULT_ADAPTERS = {
    "season": "cv.adapters.season:SeasonAdapter",
    "store": "cv.adapters.store:EngineStore",
    "save_writer": "cv.adapters.savewriter:CodecSaveWriter",
    "guard": "cv.adapters.guard:RosterGuard",
    "exporter": "cv.adapters.exporter:SiteExporter",
}


def _adapter(value, name, engine="fbpb3"):
    if not value and engine == "zengm":
        value = ZENGM_ADAPTERS.get(name, "")
    if value in ("off", "none", "-"):
        return ""
    return value or DEFAULT_ADAPTERS[name]


def read_dotenv(path: Path) -> dict[str, str]:
    values = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def _flag(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class League:
    key: str
    save_name: str


@dataclass(frozen=True)
class Config:
    repo: Path = REPO
    game_dir: Path = Path(DEFAULT_GAME_DIR)
    docs_dir: Path = Path(DEFAULT_DOCS)
    data_dir: Path = REPO / "var"
    web_data_dir: Path = REPO / "web" / "data"
    pages_worktree: Path = REPO / "var" / "pages"
    pages_branch: str = "gh-pages"
    pages_remote: str = "origin"
    timezone: str = "America/Chicago"
    run_hour: int = 19
    days_per_sim: int = 14
    preseason_days: dict = field(default_factory=lambda: dict(DEFAULT_PRESEASON))
    regular_days: dict = field(default_factory=lambda: dict(DEFAULT_REGULAR))
    playoff_days: int = 14
    offseason_days: int = 14
    rehearsed_depth: bool = False
    leagues: tuple[League, ...] = tuple(League(k, s) for k, s in DEFAULT_LEAGUES)
    html_export: bool = True
    fast_paths: bool = False
    keep_open_after_run: bool = False
    write_with_game_open: bool = False
    publish: bool = True
    backups_keep: int = 14
    retry_wait_seconds: float = 30.0
    adapters: dict = field(default_factory=dict)
    engine: str = "fbpb3"

    @property
    def leaguedata(self) -> Path:
        return self.data_dir / "world" if self.engine == "zengm" else self.docs_dir / "leaguedata"

    @property
    def save_file(self) -> str:
        return "world.json" if self.engine == "zengm" else "league.dat"

    @property
    def journal_path(self) -> Path:
        return self.data_dir / "run_journal.json"

    @property
    def lock_path(self) -> Path:
        return self.data_dir / "save-operation.lock"

    @property
    def pause_path(self) -> Path:
        return self.data_dir / "PAUSED"

    @property
    def state_path(self) -> Path:
        return self.data_dir / "runner_state.json"

    @property
    def events_path(self) -> Path:
        return self.data_dir / "events.jsonl"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def fast_path_record(self) -> Path:
        return self.data_dir / "fast_paths.json"

    def preseason_for(self, key: str) -> int:
        return self.preseason_days.get(key, 14)

    def regular_for(self, key: str) -> int:
        return self.regular_days.get(key, 172)

    def league(self, key: str) -> League:
        for league in self.leagues:
            if league.key == key:
                return league
        raise KeyError(key)

    def save_dir(self, key: str) -> Path:
        return self.leaguedata / self.league(key).save_name


def _days(get, name, leagues, defaults):
    shared = get(name)
    out = {}
    for league in leagues:
        value = get(f"{name}_{league.key.upper()}") or shared
        out[league.key] = int(value) if value else defaults.get(league.key, next(iter(defaults.values())))
    return out


def load(env: dict | None = None, dotenv: Path | None = REPO / ".env") -> Config:
    pairs = read_dotenv(dotenv) if dotenv else {}
    if env is None:
        for key, value in pairs.items():
            os.environ.setdefault(key, value)
    merged = dict(pairs)
    merged.update(os.environ if env is None else env)
    get = merged.get
    data_dir = Path(get("CV_DATA_DIR") or REPO / "var")
    leagues = Config.leagues
    engine = (get("CV_ENGINE") or "fbpb3").strip().lower()
    if get("CV_LEAGUES"):
        pairs = [item.split(":", 1) for item in get("CV_LEAGUES").split(",")]
        leagues = tuple(League(k.strip(), s.strip()) for k, s in pairs)
    return Config(
        game_dir=Path(get("CV_GAME_DIR") or DEFAULT_GAME_DIR),
        docs_dir=Path(get("CV_DOCS_DIR") or DEFAULT_DOCS),
        data_dir=data_dir,
        web_data_dir=Path(get("CV_WEB_DATA_DIR") or REPO / "web" / "data"),
        pages_worktree=Path(get("CV_PAGES_WORKTREE") or data_dir / "pages"),
        pages_branch=get("CV_PAGES_BRANCH") or "gh-pages",
        pages_remote=get("CV_PAGES_REMOTE") or "origin",
        timezone=get("CV_TZ") or "America/Chicago",
        run_hour=int(get("CV_RUN_HOUR") or 19),
        days_per_sim=int(get("CV_DAYS_PER_SIM") or 14),
        preseason_days=_days(get, "CV_PRESEASON_DAYS", leagues, DEFAULT_PRESEASON),
        regular_days=_days(get, "CV_REGULAR_DAYS", leagues, DEFAULT_REGULAR),
        playoff_days=int(get("CV_PLAYOFF_DAYS") or 58),
        offseason_days=int(get("CV_OFFSEASON_DAYS") or 14),
        rehearsed_depth=_flag(get("CV_REHEARSED_DEPTH"), False),
        leagues=leagues,
        html_export=_flag(get("CV_HTML_EXPORT"), True),
        fast_paths=_flag(get("CV_FAST_PATHS"), False),
        keep_open_after_run=_flag(get("CV_KEEP_OPEN"), False),
        write_with_game_open=_flag(get("CV_WRITE_WITH_GAME_OPEN"), False),
        publish=_flag(get("CV_PUBLISH"), True),
        backups_keep=int(get("CV_BACKUPS_KEEP") or 14),
        retry_wait_seconds=float(get("CV_RETRY_WAIT") or 30),
        adapters={name: _adapter(get(f"CV_{name.upper()}"), name, engine) for name in DEFAULT_ADAPTERS},
        engine=engine,
    )
