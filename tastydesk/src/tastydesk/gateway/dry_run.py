from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Protocol

from tastytrade.instruments import Option
from tastytrade.order import LimitOrder, OrderAction, OrderTimeInForce

from tastydesk.analyst.schema import DryRunBlock, ProposedTicket
from tastydesk.broker.accounts import get_account
from tastydesk.broker.session import open_session
from tastydesk.config import DeskConfig
from tastydesk.db.models import TicketDraft
from tastydesk.db.store import BookStore
from tastydesk.gateway.audit import record_audit
from tastydesk.gateway.caps import additional_short_qty, check_caps, notional_for
from tastydesk.gateway.killswitch import kill_switch_engaged
from tastydesk.occ import parse_occ
from tastydesk.risk.engine import RiskContext, evaluate_ticket, has_hard_block
from tastydesk.risk.rules import rule_kill_switch


class PlaceOrderFn(Protocol):
    async def __call__(self, session: object, order: object, *, dry_run: bool) -> object: ...


def _unplaced_payload(ticket: ProposedTicket) -> dict[str, Any]:
    return {
        "account_number": ticket.account_number,
        "order_type": ticket.order_type,
        "time_in_force": ticket.time_in_force,
        "price": ticket.limit_price,
        "legs": [
            {
                "symbol": leg.symbol,
                "instrument_type": leg.instrument_type,
                "action": leg.action,
                "quantity": leg.quantity,
            }
            for leg in ticket.legs
        ],
        "id": None,
    }


def _local_bp_estimate(ticket: ProposedTicket) -> dict[str, Any]:
    notion = notional_for(ticket)
    change = -min(notion * Decimal("0.20"), Decimal("2500"))
    if ticket.intent in {"close", "cc_close"}:
        change = abs(change)
    return {
        "change_in_buying_power": str(change),
        "source": "local_estimate",
        "is_spread": ticket.strategy_plugin == "credit_spread",
    }


def to_ticket_draft(ctx: RiskContext, ticket: ProposedTicket) -> TicketDraft:
    first = ticket.legs[0] if ticket.legs else None
    parsed = parse_occ(first.symbol) if first else None
    meta = ctx.option_meta.get(first.symbol) if first else None
    greek = ctx.greeks.get(first.symbol) if first else None
    dte = None
    if meta is not None:
        dte = meta.days_to_expiration
    elif parsed is not None:
        dte = (parsed.expiration - date.today()).days
    cash_settled = bool(meta and "cash" in meta.settlement_type.lower())
    short_delta = greek.delta if greek else None
    max_loss = None
    if ticket.strategy_plugin == "credit_spread" and len(ticket.legs) >= 2:
        short_p = parse_occ(ticket.legs[0].symbol)
        long_p = parse_occ(ticket.legs[1].symbol)
        if short_p and long_p:
            width = abs(short_p.strike - long_p.strike) * Decimal("100")
            credit = abs(Decimal(ticket.limit_price or "0")) * Decimal("100")
            max_loss = width - credit
    return TicketDraft(
        account_number=ticket.account_number,
        strategy_plugin=ticket.strategy_plugin,
        intent=ticket.intent,
        underlying_symbol=ticket.underlying_symbol,
        short_qty=additional_short_qty(ticket),
        notional=notional_for(ticket),
        dte=dte,
        short_delta=short_delta,
        is_cash_settled=cash_settled,
        max_loss=max_loss,
    )


def _from_broker_response(response: object) -> DryRunBlock:
    order = getattr(response, "order", None)
    broker_id = getattr(order, "id", None)
    if broker_id is not None:
        raise RuntimeError("dry-run UnplacedOrder must not have an id")
    bp = getattr(response, "buying_power_effect", None)
    fees = getattr(response, "fee_calculation", None)
    warnings = list(getattr(response, "warnings", None) or [])
    errors = list(getattr(response, "errors", None) or [])
    if order is None:
        unplaced: dict[str, Any] = {"id": None}
    elif hasattr(order, "model_dump"):
        unplaced = order.model_dump(mode="json")
        unplaced["id"] = None
    else:
        unplaced = {"repr": str(order), "id": None}
    if bp is None:
        bp_dict: dict[str, Any] | None = None
    elif hasattr(bp, "model_dump"):
        bp_dict = bp.model_dump(mode="json")
    elif isinstance(bp, dict):
        bp_dict = bp
    else:
        bp_dict = {"repr": str(bp)}
    fee_dict: dict[str, Any] | None
    if fees is None:
        fee_dict = None
    elif isinstance(fees, dict):
        fee_dict = fees
    else:
        fee_dict = {"repr": str(fees)}
    status = "broker_rejected_dry_run" if errors else "ok"
    return DryRunBlock(
        status=status,  # type: ignore[arg-type]
        buying_power_effect=bp_dict,
        unplaced_order=unplaced,
        fee_calculation=fee_dict,
        warnings=[str(w) for w in warnings],
        errors=[str(e) for e in errors],
        broker_order_id=None,
    )


async def dry_run_ticket(
    ticket: ProposedTicket,
    ctx: RiskContext,
    store: BookStore,
    *,
    place_order: PlaceOrderFn | None = None,
) -> ProposedTicket:
    """Always dry-run. Live send is unreachable in this build."""
    config: DeskConfig = ctx.config
    if config.live_sends:
        raise RuntimeError("live_sends is not implemented; Phase 5 was cut from this desk")
    if kill_switch_engaged(config):
        ticket.dry_run = DryRunBlock(
            status="broker_rejected_dry_run",
            errors=["kill switch engaged"],
            broker_order_id=None,
        )
        ticket.risk.findings.extend(rule_kill_switch(True))
        ticket.risk.hard_block = True
        record_audit(
            store,
            actor="gateway",
            action="dry_run_blocked_kill",
            account_number=ticket.account_number,
            request=ticket.to_json(),
            response={"status": ticket.dry_run.status, "errors": ticket.dry_run.errors},
            dry_run=True,
            broker_order_id=None,
        )
        return ticket

    draft = to_ticket_draft(ctx, ticket)
    findings = evaluate_ticket(ctx, draft)
    findings.extend(check_caps(ticket, config.risk))
    ticket.risk.findings = findings
    ticket.risk.hard_block = has_hard_block(findings)

    if place_order is not None:
        order = _unplaced_payload(ticket)
        response = await place_order(None, order, dry_run=True)
        ticket.dry_run = _from_broker_response(response)
    elif config.has_broker_credentials:
        session = open_session(config)
        account = await get_account(session, ticket.account_number)
        legs = []
        for leg in ticket.legs:
            option = await Option.get(session, leg.symbol)
            action = OrderAction(leg.action)
            legs.append(option.build_leg(leg.quantity, action))
        price = Decimal(ticket.limit_price or "0")
        sdk_order = LimitOrder(
            time_in_force=OrderTimeInForce.DAY,
            price=price,
            legs=legs,
        )
        response = await account.place_order(session, sdk_order, dry_run=True)
        ticket.dry_run = _from_broker_response(response)
    else:
        ticket.dry_run = DryRunBlock(
            status="ok",
            buying_power_effect=_local_bp_estimate(ticket),
            unplaced_order=_unplaced_payload(ticket),
            warnings=["dry_run used a local BP estimate; no broker session"],
            errors=[],
            broker_order_id=None,
        )

    ticket.dry_run.broker_order_id = None
    record_audit(
        store,
        actor="gateway",
        action="dry_run",
        account_number=ticket.account_number,
        request={"ticket_id": ticket.ticket_id, "legs": [leg.symbol for leg in ticket.legs]},
        response={
            "status": ticket.dry_run.status,
            "broker_order_id": None,
            "buying_power_effect": ticket.dry_run.buying_power_effect,
        },
        dry_run=True,
        broker_order_id=None,
    )
    return ticket
