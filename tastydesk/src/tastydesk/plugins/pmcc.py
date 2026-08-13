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


class PmccPlugin(StrategyPluginProtocol):
    name = "pmcc"

    def required_fields(self) -> list[str]:
        return ["long_call.dte", "short_call.dte", "short_call.delta"]

    def screen_entry(self, rows: list[ScreenerRow], account_number: str) -> list[ProposedTicket]:
        tickets: list[ProposedTicket] = []
        for row in rows:
            if row.strategy_plugin != "pmcc":
                continue
            if row.option_symbol is None or row.long_symbol is None:
                continue
            short = parse_occ(row.option_symbol)
            long = parse_occ(row.long_symbol)
            if short is None or long is None or not short.is_call or not long.is_call:
                continue
            tickets.append(
                ProposedTicket(
                    ticket_id=new_ticket_id("open", row.option_symbol, account_number),
                    account_number=account_number,
                    strategy_plugin="pmcc",
                    intent="open",
                    campaign_id=None,
                    underlying_symbol=row.underlying_symbol,
                    legs=[
                        ProposedLeg(
                            symbol=row.long_symbol,
                            instrument_type="Equity Option",
                            action="Buy to Open",
                            quantity=1,
                        ),
                        ProposedLeg(
                            symbol=row.option_symbol,
                            instrument_type="Equity Option",
                            action="Sell to Open",
                            quantity=1,
                        ),
                    ],
                    order_type="Limit",
                    time_in_force="Day",
                    limit_price=None if row.credit is None else str(-abs(row.credit)),
                    quantity_unit=1,
                    risk=RiskBlock(),
                    dry_run=DryRunBlock(),
                    created_at=utcnow(),
                    notes=["PMCC candidate (long LEAP + short call). Confirm is persist-only."],
                )
            )
        return tickets

    def manage(self, ctx: ManageContext) -> list[ProposedTicket]:
        pos = ctx.position
        if pos.instrument_type != "Equity Option" or not pos.is_short:
            return []
        parsed = parse_occ(pos.symbol)
        if parsed is None or not parsed.is_call:
            return []
        if ctx.captured is None or ctx.captured < Decimal("0.50"):
            return []
        qty = int(abs(pos.quantity))
        return [
            ProposedTicket(
                ticket_id=new_ticket_id("cc_close", pos.symbol, ctx.account_number),
                account_number=ctx.account_number,
                strategy_plugin="pmcc",
                intent="cc_close",
                campaign_id=None if ctx.campaign is None else ctx.campaign.id,
                underlying_symbol=pos.underlying_symbol,
                legs=[
                    ProposedLeg(
                        symbol=pos.symbol,
                        instrument_type="Equity Option",
                        action="Buy to Close",
                        quantity=qty,
                    )
                ],
                order_type="Limit",
                time_in_force="Day",
                limit_price=str(-abs(pos.display_mark)),
                quantity_unit=qty,
                risk=RiskBlock(),
                dry_run=DryRunBlock(),
                created_at=utcnow(),
                notes=["PMCC short-call close. The LEAP is not closed by this ticket."],
            )
        ]
