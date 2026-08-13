from __future__ import annotations

from tastydesk.config import DeskConfig


def gateway_blocks_live(_config: DeskConfig) -> bool:
    """Phase 1 never sends orders, regardless of config.live_sends."""
    return True
