from __future__ import annotations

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
from tastydesk.occ import parse_occ
from tastydesk.plugins.base import ManageContext, StrategyPluginProtocol


class CreditSpreadPlugin(StrategyPluginProtocol):
    name = "credit_spread"

    def required_fields(self) -> list[str]:
        return ["short_option", "long_option", "width", "credit"]

    def screen_entry(self, rows: list[ScreenerRow], account_number: str) -> list[ProposedTicket]:
        tickets: list[ProposedTicket] = []
        for row in rows:
            if row.strategy_plugin != "credit_spread":
                continue
            if row.option_symbol is None or row.long_symbol is None:
                continue
            short = parse_occ(row.option_symbol)
            long = parse_occ(row.long_symbol)
            if short is None or long is None:
                continue
            if short.expiration != long.expiration or short.option_type != long.option_type:
                continue
            tickets.append(
                ProposedTicket(
                    ticket_id=new_ticket_id("open", row.option_symbol, account_number),
                    account_number=account_number,
                    strategy_plugin="credit_spread",
                    intent="open",
                    campaign_id=None,
                    underlying_symbol=row.underlying_symbol,
                    legs=[
                        ProposedLeg(
                            symbol=row.option_symbol,
                            instrument_type="Equity Option",
                            action="Sell to Open",
                            quantity=1,
                        ),
                        ProposedLeg(
                            symbol=row.long_symbol,
                            instrument_type="Equity Option",
                            action="Buy to Open",
                            quantity=1,
                        ),
                    ],
                    order_type="Limit",
                    time_in_force="Day",
                    limit_price=None if row.credit is None else str(row.credit),
                    quantity_unit=1,
                    risk=RiskBlock(),
                    dry_run=DryRunBlock(),
                    created_at=utcnow(),
                    notes=["Put credit spread candidate. Confirm is persist-only."],
                )
            )
        return tickets

    def manage(self, ctx: ManageContext) -> list[ProposedTicket]:
        if ctx.captured is None or ctx.captured < Decimal("0.50"):
            return []
        if ctx.position.instrument_type != "Equity Option" or not ctx.position.is_short:
            return []
        qty = int(abs(ctx.position.quantity))
        return [
            ProposedTicket(
                ticket_id=new_ticket_id("close", ctx.position.symbol, ctx.account_number),
                account_number=ctx.account_number,
                strategy_plugin="credit_spread",
                intent="close",
                campaign_id=None if ctx.campaign is None else ctx.campaign.id,
                underlying_symbol=ctx.position.underlying_symbol,
                legs=[
                    ProposedLeg(
                        symbol=ctx.position.symbol,
                        instrument_type="Equity Option",
                        action="Buy to Close",
                        quantity=qty,
                    )
                ],
                order_type="Limit",
                time_in_force="Day",
                limit_price=str(-abs(ctx.position.display_mark)),
                quantity_unit=qty,
                risk=RiskBlock(),
                dry_run=DryRunBlock(),
                created_at=utcnow(),
                notes=["Spread close proposed at the captured-premium warning. Do not drop the long."],
            )
        ]
