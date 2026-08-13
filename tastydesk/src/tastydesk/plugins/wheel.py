from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from tastydesk.analyst.schema import (
    DryRunBlock,
    ProposedLeg,
    ProposedTicket,
    RiskBlock,
    new_ticket_id,
    utcnow,
)
from tastydesk.db.models import ScreenerRow
from tastydesk.occ import format_occ
from tastydesk.plugins.base import ManageContext, StrategyPluginProtocol


class WheelPlugin(StrategyPluginProtocol):
    name = "wheel"

    def required_fields(self) -> list[str]:
        return ["equity.position", "campaign.effective_basis", "trading_status.short_calls_enabled"]

    def screen_entry(self, rows: list[ScreenerRow], account_number: str) -> list[ProposedTicket]:
        return []

    def manage(self, ctx: ManageContext) -> list[ProposedTicket]:
        pos = ctx.position
        camp = ctx.campaign
        if camp is None or camp.status != "assigned":
            return []
        if pos.instrument_type != "Equity" or pos.is_short:
            return []
        if camp.shares_qty <= 0:
            return []
        contracts = int(abs(pos.quantity) // 100)
        if contracts < 1:
            return []
        basis = camp.effective_basis or camp.share_avg_price or pos.average_open_price
        strike = Decimal(basis).quantize(Decimal("1"))
        expiration = (ctx.meta.expiration_date if ctx.meta else pos.updated_at.date()) + timedelta(
            days=35
        )
        symbol = format_occ(pos.underlying_symbol, expiration, "C", strike)
        return [
            ProposedTicket(
                ticket_id=new_ticket_id("cc_open", pos.symbol, ctx.account_number),
                account_number=ctx.account_number,
                strategy_plugin="wheel",
                intent="cc_open",
                campaign_id=camp.id,
                underlying_symbol=pos.underlying_symbol,
                legs=[
                    ProposedLeg(
                        symbol=symbol,
                        instrument_type="Equity Option",
                        action="Sell to Open",
                        quantity=contracts,
                    )
                ],
                order_type="Limit",
                time_in_force="Day",
                limit_price="1.00",
                quantity_unit=contracts,
                risk=RiskBlock(),
                dry_run=DryRunBlock(),
                created_at=utcnow(),
                notes=[
                    "Covered call proposed after assignment. Overnight gap risk is not removed by this ticket."
                ],
            )
        ]
