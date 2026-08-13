from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from tastydesk.db.models import (
    CampaignRow,
    GreeksRow,
    MetricsRow,
    OptionMetaRow,
    PositionRow,
    QuoteRow,
    ScreenerRow,
    StrategyPlugin,
)
from tastydesk.analyst.schema import ProposedTicket


@dataclass
class ManageContext:
    account_number: str
    position: PositionRow
    campaign: CampaignRow | None
    meta: OptionMetaRow | None
    greeks: GreeksRow | None
    quote: QuoteRow | None
    metrics: MetricsRow | None
    captured: Decimal | None
    dte: int | None
    plugin_cfg: dict[str, object]
    risk_cfg: dict[str, object]


class StrategyPluginProtocol:
    name: StrategyPlugin

    def required_fields(self) -> list[str]:
        raise NotImplementedError

    def screen_entry(self, rows: list[ScreenerRow], account_number: str) -> list[ProposedTicket]:
        raise NotImplementedError

    def manage(self, ctx: ManageContext) -> list[ProposedTicket]:
        raise NotImplementedError
