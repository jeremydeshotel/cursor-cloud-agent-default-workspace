from __future__ import annotations

from pathlib import Path

from tastydesk.config import DeskConfig


def kill_switch_engaged(config: DeskConfig) -> bool:
    if config.kill_env:
        return True
    path: Path = config.kill_switch_path
    return path.exists()
