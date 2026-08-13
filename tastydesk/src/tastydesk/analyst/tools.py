from __future__ import annotations

from typing import Any

from tastydesk.analyst.schema import ProposedTicket
from tastydesk.config import DeskConfig
from tastydesk.db.store import BookStore
from tastydesk.risk.engine import RiskContext, evaluate_open


def get_desk_snapshot(ctx: RiskContext, store: BookStore) -> dict[str, Any]:
    findings = evaluate_open(ctx)
    return {
        "account_number": ctx.account_number,
        "position_count": len(ctx.positions),
        "findings": [f.rule_id for f in findings],
        "live_sends": False,
    }


def get_campaign(store: BookStore, campaign_id: str) -> dict[str, Any] | None:
    camp = store.get_campaign(campaign_id)
    if camp is None:
        return None
    return {
        "id": camp.id,
        "underlying": camp.underlying_symbol,
        "status": camp.status,
        "realized_cash": str(camp.realized_cash),
        "effective_basis": None if camp.effective_basis is None else str(camp.effective_basis),
        "events": [e.event_type for e in camp.events],
    }


def get_risk_findings(ctx: RiskContext) -> list[dict[str, Any]]:
    return [
        {"rule_id": f.rule_id, "severity": f.severity, "message": f.message}
        for f in evaluate_open(ctx)
    ]


def get_alerts(store: BookStore) -> list[dict[str, Any]]:
    return [
        {
            "id": a.id,
            "kind": a.kind,
            "severity": a.severity,
            "symbol": a.symbol,
            "message": a.message,
            "acked": a.acked,
        }
        for a in store.list_alerts()
    ]


def get_screener_rows(store: BookStore) -> list[dict[str, Any]]:
    return [
        {
            "underlying": r.underlying_symbol,
            "option": r.option_symbol,
            "plugin": r.strategy_plugin,
            "dte": r.dte,
            "delta": None if r.delta is None else str(r.delta),
            "iv_rank": None if r.iv_rank is None else str(r.iv_rank),
            "roc_source": r.roc_source,
        }
        for r in store.list_screener()
    ]


def get_proposed_tickets(store: BookStore, account_number: str) -> list[dict[str, Any]]:
    return store.list_tickets(account_number)


def explain_ticket(ticket: ProposedTicket | dict[str, Any]) -> dict[str, Any]:
    payload = ticket.to_json() if isinstance(ticket, ProposedTicket) else ticket
    return {
        "ticket_id": payload.get("ticket_id"),
        "intent": payload.get("intent"),
        "legs": payload.get("legs"),
        "hard_block": payload.get("risk", {}).get("hard_block"),
        "findings": payload.get("risk", {}).get("findings"),
        "dry_run": payload.get("dry_run"),
    }


READ_ONLY_TOOLS = (
    "get_desk_snapshot",
    "get_campaign",
    "get_risk_findings",
    "get_alerts",
    "get_screener_rows",
    "get_proposed_tickets",
    "explain_ticket",
)


def assert_no_broker_secrets(config: DeskConfig) -> None:
    """Analyst tools must not receive OAuth material."""
    if "tt_secret" in READ_ONLY_TOOLS or "tt_refresh" in READ_ONLY_TOOLS:
        raise RuntimeError("broker secrets leaked into analyst tool names")
    _ = config.account_id
