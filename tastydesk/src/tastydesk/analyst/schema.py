from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from tastydesk.db.models import (
    AnalystStance,
    DryRunStatus,
    Finding,
    InstrumentKind,
    LegAction,
    OrderKind,
    StrategyPlugin,
    TicketIntent,
    TimeInForce,
)


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Finding):
        return {
            "rule_id": value.rule_id,
            "severity": value.severity,
            "message": value.message,
            "inputs": {k: _jsonable(v) for k, v in value.inputs.items()},
            "threshold": _jsonable(value.threshold),
            "actual": _jsonable(value.actual),
        }
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


@dataclass
class ProposedLeg:
    symbol: str
    instrument_type: InstrumentKind
    action: LegAction
    quantity: int


@dataclass
class DryRunBlock:
    status: DryRunStatus = "not_run"
    buying_power_effect: dict[str, Any] | None = None
    unplaced_order: dict[str, Any] | None = None
    fee_calculation: dict[str, Any] | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    broker_order_id: None = None


@dataclass
class RiskBlock:
    findings: list[Finding] = field(default_factory=list)
    hard_block: bool = False


@dataclass
class ProposedTicket:
    ticket_id: str
    account_number: str
    strategy_plugin: StrategyPlugin
    intent: TicketIntent
    campaign_id: str | None
    underlying_symbol: str
    legs: list[ProposedLeg]
    order_type: OrderKind
    time_in_force: TimeInForce
    limit_price: str | None
    quantity_unit: int
    risk: RiskBlock
    dry_run: DryRunBlock
    created_at: datetime
    complex: dict[str, Any] | None = None
    confirmed_at: datetime | None = None
    analyst_stance: AnalystStance | None = None
    analyst_rank: int | None = None
    notes: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        payload = {
            "ticket_id": self.ticket_id,
            "account_number": self.account_number,
            "strategy_plugin": self.strategy_plugin,
            "intent": self.intent,
            "campaign_id": self.campaign_id,
            "underlying_symbol": self.underlying_symbol,
            "legs": [asdict(leg) for leg in self.legs],
            "order_type": self.order_type,
            "time_in_force": self.time_in_force,
            "limit_price": self.limit_price,
            "quantity_unit": self.quantity_unit,
            "complex": self.complex,
            "risk": {
                "findings": [_jsonable(item) for item in self.risk.findings],
                "hard_block": self.risk.hard_block,
            },
            "dry_run": {
                "status": self.dry_run.status,
                "buying_power_effect": _jsonable(self.dry_run.buying_power_effect),
                "unplaced_order": _jsonable(self.dry_run.unplaced_order),
                "fee_calculation": _jsonable(self.dry_run.fee_calculation),
                "warnings": list(self.dry_run.warnings),
                "errors": list(self.dry_run.errors),
                "broker_order_id": None,
            },
            "created_at": self.created_at.isoformat(),
            "confirmed_at": None if self.confirmed_at is None else self.confirmed_at.isoformat(),
            "analyst_stance": self.analyst_stance,
            "analyst_rank": self.analyst_rank,
            "notes": list(self.notes),
        }
        return payload


def new_ticket_id(intent: TicketIntent, symbol: str, account: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"tastydesk:{account}:{intent}:{symbol}"))


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


AnalystMode = Literal["deterministic", "llm"]
