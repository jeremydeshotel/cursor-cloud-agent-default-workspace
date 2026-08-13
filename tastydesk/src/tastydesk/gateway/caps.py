from __future__ import annotations

from decimal import Decimal
from typing import assert_never

from tastydesk.analyst.schema import ProposedTicket
from tastydesk.db.models import Finding, TicketIntent
from tastydesk.occ import parse_occ
from tastydesk.risk.findings import finding


def additional_short_qty(ticket: ProposedTicket) -> Decimal:
    sto = Decimal("0")
    btc = Decimal("0")
    for leg in ticket.legs:
        if leg.instrument_type != "Equity Option":
            continue
        if leg.action == "Sell to Open":
            sto += Decimal(leg.quantity)
        elif leg.action == "Buy to Close":
            btc += Decimal(leg.quantity)
    intent: TicketIntent = ticket.intent
    match intent:
        case "open" | "cc_open":
            return sto
        case "roll":
            extra = sto - btc
            return extra if extra > 0 else Decimal("0")
        case "close" | "cc_close":
            return Decimal("0")
        case _ as unreachable:
            assert_never(unreachable)


def notional_for(ticket: ProposedTicket) -> Decimal:
    total = Decimal("0")
    for leg in ticket.legs:
        if leg.action != "Sell to Open":
            continue
        parsed = parse_occ(leg.symbol)
        if parsed is None:
            continue
        total += parsed.strike * Decimal("100") * Decimal(leg.quantity)
    if total == 0 and ticket.limit_price:
        total = abs(Decimal(ticket.limit_price)) * Decimal("100") * Decimal(ticket.quantity_unit)
    return total


def check_caps(ticket: ProposedTicket, risk: dict) -> list[Finding]:
    max_contracts = Decimal(str(risk.get("max_contracts_per_order") or 5))
    max_notional = Decimal(str(risk.get("max_notional_per_order") or 50000))
    out: list[Finding] = []
    if Decimal(ticket.quantity_unit) > max_contracts:
        out.append(
            finding(
                "max_contracts_order",
                "hard_block",
                "Ticket quantity is above the per-order contract cap.",
                inputs={"quantity_unit": ticket.quantity_unit},
                threshold=str(max_contracts),
                actual=str(ticket.quantity_unit),
            )
        )
    notion = notional_for(ticket)
    if notion > max_notional:
        out.append(
            finding(
                "max_notional_order",
                "hard_block",
                "Ticket notional is above the per-order cap.",
                inputs={"notional": str(notion)},
                threshold=str(max_notional),
                actual=str(notion),
            )
        )
    return out
