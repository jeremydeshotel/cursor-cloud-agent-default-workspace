from __future__ import annotations

from typing import assert_never

from tastydesk.config import DeskConfig
from tastydesk.db.models import StrategyPlugin
from tastydesk.plugins.base import StrategyPluginProtocol
from tastydesk.plugins.credit_spread import CreditSpreadPlugin
from tastydesk.plugins.pmcc import PmccPlugin
from tastydesk.plugins.short_put import ShortPutPlugin
from tastydesk.plugins.wheel import WheelPlugin

_INSTANCES: dict[StrategyPlugin, StrategyPluginProtocol] = {
    "short_put": ShortPutPlugin(),
    "wheel": WheelPlugin(),
    "credit_spread": CreditSpreadPlugin(),
    "pmcc": PmccPlugin(),
}


def get_plugin(name: StrategyPlugin) -> StrategyPluginProtocol:
    match name:
        case "short_put" | "wheel" | "credit_spread" | "pmcc":
            return _INSTANCES[name]
        case _ as unreachable:
            assert_never(unreachable)


def enabled_plugins(config: DeskConfig) -> list[StrategyPluginProtocol]:
    allowed = list(config.risk.get("plugins") or ["short_put", "wheel", "credit_spread", "pmcc"])
    out: list[StrategyPluginProtocol] = []
    for name in ("short_put", "wheel", "credit_spread", "pmcc"):
        if name in allowed:
            out.append(get_plugin(name))
    return out
