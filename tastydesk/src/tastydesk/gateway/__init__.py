from __future__ import annotations

from tastydesk.config import DeskConfig
from tastydesk.gateway.dry_run import dry_run_ticket
from tastydesk.gateway.killswitch import kill_switch_engaged


def gateway_blocks_live(_config: DeskConfig) -> bool:
    """Phases 1–4 never send orders, regardless of config.live_sends."""
    return True


__all__ = ["dry_run_ticket", "gateway_blocks_live", "kill_switch_engaged"]
