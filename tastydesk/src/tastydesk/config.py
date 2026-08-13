from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_ENV = """# Local desk secrets — never commit this file.
TT_SECRET=
TT_REFRESH=
TASTYDESK_ACCOUNT_ID=DEMO0001
TASTYDESK_KILL=0
TASTYDESK_DEMO=1
TASTYDESK_CONFIG_DIR=
TASTYDESK_DB_PATH=
ANALYST_API_KEY=
"""


def project_root() -> Path:
    override = os.environ.get("TASTYDESK_ROOT")
    if override:
        return Path(override).resolve()
    return Path(__file__).resolve().parents[2]


def ensure_env_file(root: Path | None = None) -> Path:
    """Create `.env` from `.env.example` (or demo defaults) when the file is missing."""
    base = root or project_root()
    env_path = base / ".env"
    if env_path.exists():
        return env_path
    example = base / ".env.example"
    if example.exists():
        env_path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        env_path.write_text(DEFAULT_ENV, encoding="utf-8")
    return env_path


def config_dir() -> Path:
    override = os.environ.get("TASTYDESK_CONFIG_DIR")
    if override:
        return Path(override).resolve()
    return project_root() / "config"


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping: {path}")
    return data


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    tt_secret: str | None = Field(default=None, validation_alias="TT_SECRET")
    tt_refresh: str | None = Field(default=None, validation_alias="TT_REFRESH")
    account_id: str | None = Field(default=None, validation_alias="TASTYDESK_ACCOUNT_ID")
    kill: bool = Field(default=False, validation_alias="TASTYDESK_KILL")
    demo: bool = Field(default=False, validation_alias="TASTYDESK_DEMO")
    db_path: str | None = Field(default=None, validation_alias="TASTYDESK_DB_PATH")
    analyst_api_key: str | None = Field(default=None, validation_alias="ANALYST_API_KEY")


@dataclass
class DeskConfig:
    account_id: str
    poll_seconds: int
    host: str
    port: int
    live_sends: bool
    use_oco_on_entry: bool
    db_path: Path
    roll_gap_days: int
    is_test_session: bool
    kill_switch_path: Path
    risk: dict[str, Any]
    plugins: dict[str, Any]
    sectors: dict[str, str]
    tt_secret: str | None
    tt_refresh: str | None
    kill_env: bool
    demo: bool
    analyst_api_key: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def has_broker_credentials(self) -> bool:
        return bool(self.tt_secret and self.tt_refresh and self.account_id)


def load_config(root: Path | None = None) -> DeskConfig:
    if root is not None:
        os.environ["TASTYDESK_ROOT"] = str(root)
    load_dotenv(ensure_env_file(project_root()), override=False)
    env = EnvSettings()
    cfg_dir = config_dir()
    desk = _load_yaml(cfg_dir / "desk.yaml")
    risk = _load_yaml(cfg_dir / "risk.yaml")
    plugins = _load_yaml(cfg_dir / "plugins.yaml")
    sectors_raw = _load_yaml(cfg_dir / "sectors.yaml")
    sectors = {str(k).upper(): str(v) for k, v in sectors_raw.items()}

    account_id = env.account_id or str(desk.get("account_id") or "")
    db_raw = env.db_path or str(desk.get("db_path") or "data/tastydesk.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = project_root() / db_path

    kill_path = Path(str(desk.get("kill_switch_path") or "config/kill.switch"))
    if not kill_path.is_absolute():
        kill_path = project_root() / kill_path

    return DeskConfig(
        account_id=account_id,
        poll_seconds=int(desk.get("poll_seconds") or 30),
        host=str(desk.get("host") or "127.0.0.1"),
        port=int(desk.get("port") or 8477),
        live_sends=bool(desk.get("live_sends")),
        use_oco_on_entry=bool(desk.get("use_oco_on_entry") or plugins.get("use_oco_on_entry")),
        db_path=db_path,
        roll_gap_days=int(desk.get("roll_gap_days") or 3),
        is_test_session=bool(desk.get("is_test_session")),
        kill_switch_path=kill_path,
        risk=risk,
        plugins=plugins,
        sectors=sectors,
        tt_secret=env.tt_secret,
        tt_refresh=env.tt_refresh,
        kill_env=bool(env.kill),
        demo=bool(env.demo),
        analyst_api_key=env.analyst_api_key or None,
        extra={"use_oco_on_entry": bool(desk.get("use_oco_on_entry"))},
    )
