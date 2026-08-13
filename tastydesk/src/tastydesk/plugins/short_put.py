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
from tastydesk.occ import format_occ, parse_occ
from tastydesk.plugins.base import ManageContext, StrategyPluginProtocol


def _cfg_num(cfg: dict[str, object], *keys: str, default: str) -> Decimal:
    cur: object = cfg
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return Decimal(default)
        cur = cur[key]
    return Decimal(str(cur))


class ShortPutPlugin(StrategyPluginProtocol):
    name = "short_put"

    def required_fields(self) -> list[str]:
        return [
            "position",
            "option.dte",
            "greeks.delta",
            "mark",
            "campaign.opening_credit",
        ]

    def screen_entry(self, rows: list[ScreenerRow], account_number: str) -> list[ProposedTicket]:
        tickets: list[ProposedTicket] = []
        for row in rows:
            if row.strategy_plugin not in (None, "short_put"):
                continue
            if row.option_symbol is None or row.dte is None or row.delta is None:
                continue
            if row.dte < 21 or row.dte > 45:
                continue
            if abs(row.delta) > Decimal("0.30"):
                continue
            parsed = parse_occ(row.option_symbol)
            if parsed is None or not parsed.is_put:
                continue
            qty = 1
            tickets.append(
                ProposedTicket(
                    ticket_id=new_ticket_id("open", row.option_symbol, account_number),
                    account_number=account_number,
                    strategy_plugin="short_put",
                    intent="open",
                    campaign_id=None,
                    underlying_symbol=row.underlying_symbol,
                    legs=[
                        ProposedLeg(
                            symbol=row.option_symbol,
                            instrument_type="Equity Option",
                            action="Sell to Open",
                            quantity=qty,
                        )
                    ],
                    order_type="Limit",
                    time_in_force="Day",
                    limit_price=None if row.credit is None else str(row.credit),
                    quantity_unit=qty,
                    risk=RiskBlock(),
                    dry_run=DryRunBlock(),
                    created_at=utcnow(),
                    notes=["Entry candidate from screener. Confirm is persist-only."],
                )
            )
        return tickets

    def manage(self, ctx: ManageContext) -> list[ProposedTicket]:
        pos = ctx.position
        if pos.instrument_type != "Equity Option" or not pos.is_short:
            return []
        parsed = parse_occ(pos.symbol)
        if parsed is None or not parsed.is_put:
            return []
        qty = int(abs(pos.quantity))
        close_warn = _cfg_num(ctx.risk_cfg, "manage", "close_warn", default="0.50")
        challenge = _cfg_num(ctx.risk_cfg, "manage", "delta_challenge", default="0.40")
        dte_warn = int(_cfg_num(ctx.risk_cfg, "manage", "dte_warn", default="21"))
        abs_delta = abs(ctx.greeks.delta) if ctx.greeks and ctx.greeks.delta is not None else None
        captured = ctx.captured
        if captured is not None and captured >= close_warn:
            return [_close_ticket(ctx, qty)]
        challenged = False
        if abs_delta is not None and abs_delta >= challenge:
            challenged = True
        if ctx.dte is not None and ctx.dte <= dte_warn:
            challenged = True
        if challenged:
            return [_roll_ticket(ctx, qty, parsed.strike)]
        return []


def _close_ticket(ctx: ManageContext, qty: int) -> ProposedTicket:
    mark = ctx.position.display_mark
    return ProposedTicket(
        ticket_id=new_ticket_id("close", ctx.position.symbol, ctx.account_number),
        account_number=ctx.account_number,
        strategy_plugin="short_put",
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
        limit_price=str(-abs(mark)),
        quantity_unit=qty,
        risk=RiskBlock(),
        dry_run=DryRunBlock(),
        created_at=utcnow(),
        notes=["Close proposed because premium captured is at the warning threshold."],
    )


def _roll_ticket(ctx: ManageContext, qty: int, strike: Decimal) -> ProposedTicket:
    meta = ctx.meta
    parsed = parse_occ(ctx.position.symbol)
    if meta is not None:
        new_exp = meta.expiration_date + timedelta(days=28)
        new_strike = meta.strike_price - Decimal("5")
    elif parsed is not None:
        new_exp = parsed.expiration + timedelta(days=28)
        new_strike = strike - Decimal("5")
    else:
        raise ValueError("cannot roll without expiration")
    if new_strike <= 0:
        new_strike = strike
    new_symbol = format_occ(ctx.position.underlying_symbol, new_exp, "P", new_strike)
    mark = ctx.position.display_mark
    proposed_credit = mark + Decimal("0.15")
    net = proposed_credit - mark
    return ProposedTicket(
        ticket_id=new_ticket_id("roll", ctx.position.symbol, ctx.account_number),
        account_number=ctx.account_number,
        strategy_plugin="short_put",
        intent="roll",
        campaign_id=None if ctx.campaign is None else ctx.campaign.id,
        underlying_symbol=ctx.position.underlying_symbol,
        legs=[
            ProposedLeg(
                symbol=ctx.position.symbol,
                instrument_type="Equity Option",
                action="Buy to Close",
                quantity=qty,
            ),
            ProposedLeg(
                symbol=new_symbol,
                instrument_type="Equity Option",
                action="Sell to Open",
                quantity=qty,
            ),
        ],
        order_type="Limit",
        time_in_force="Day",
        limit_price=str(net),
        quantity_unit=qty,
        risk=RiskBlock(),
        dry_run=DryRunBlock(),
        created_at=utcnow(),
        notes=["Roll out/down proposed for a challenged short put. Confirm is persist-only."],
    )
