from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from tastydesk.campaign.graph import net_delta, position_credit_captured, position_mark_pnl
from tastydesk.config import DeskConfig
from tastydesk.db.models import CampaignRow, Finding, PositionRow
from tastydesk.db.store import BookStore
from tastydesk.gateway.killswitch import kill_switch_engaged
from tastydesk.risk.engine import RiskContext, evaluate_open


@dataclass
class DeskState:
    snapshot_id: int | None
    account_number: str
    source: str
    taken_at: str
    positions: list[dict[str, Any]]
    campaigns: list[CampaignRow]
    findings: list[Finding]
    hard_blocks: list[Finding]
    warns: list[Finding]
    kill_switch: bool
    live_sends: bool
    net_delta: Decimal
    cash_balance: Decimal | None
    derivative_buying_power: Decimal | None
    used_derivative_buying_power: Decimal | None
    net_liquidating_value: Decimal | None
    bp_usage: Decimal | None
    empty: bool


def load_desk_state(config: DeskConfig, store: BookStore) -> DeskState:
    snapshot_id = store.latest_snapshot_id(config.account_id or None)
    if snapshot_id is None:
        snapshot_id = store.latest_snapshot_id()
    if snapshot_id is None:
        return DeskState(
            snapshot_id=None,
            account_number=config.account_id or "",
            source="none",
            taken_at="",
            positions=[],
            campaigns=[],
            findings=[],
            hard_blocks=[],
            warns=[],
            kill_switch=kill_switch_engaged(config),
            live_sends=False,
            net_delta=Decimal("0"),
            cash_balance=None,
            derivative_buying_power=None,
            used_derivative_buying_power=None,
            net_liquidating_value=None,
            bp_usage=None,
            empty=True,
        )
    book = store.load_snapshot(snapshot_id)
    positions: list[PositionRow] = book["positions"]
    greeks = book["greeks"]
    option_meta = book["option_meta"]
    mapping = book["position_campaigns"]
    campaigns: list[CampaignRow] = book["campaigns"]
    camp_by_id = {c.id: c for c in campaigns}
    rows: list[dict[str, Any]] = []
    for pos in positions:
        greek = greeks.get(pos.symbol)
        meta = option_meta.get(pos.symbol)
        camp_id = mapping.get(pos.symbol)
        rows.append(
            {
                "position": pos,
                "delta": None if greek is None else greek.delta,
                "theta": None if greek is None else greek.theta,
                "dte": None if meta is None else meta.days_to_expiration,
                "strike": None if meta is None else meta.strike_price,
                "option_type": None if meta is None else meta.option_type,
                "settlement": None if meta is None else meta.settlement_type,
                "captured": position_credit_captured(pos),
                "mark_pnl": position_mark_pnl(pos),
                "campaign": camp_by_id.get(camp_id) if camp_id else None,
            }
        )
    ctx = RiskContext(
        account_number=book["snapshot"]["account_number"],
        positions=positions,
        config=config,
        balance=book["balance"],
        trading_status=book["trading_status"],
        option_meta=option_meta,
        greeks=greeks,
        metrics=book["metrics"],
        margin_bp_by_underlying=book["margin_bp_by_underlying"],
        net_liq_peak=book["net_liq_peak"],
    )
    findings = evaluate_open(ctx)
    balance = book["balance"]
    return DeskState(
        snapshot_id=snapshot_id,
        account_number=book["snapshot"]["account_number"],
        source=book["snapshot"]["source"],
        taken_at=book["snapshot"]["taken_at"],
        positions=rows,
        campaigns=campaigns,
        findings=findings,
        hard_blocks=[f for f in findings if f.severity == "hard_block"],
        warns=[f for f in findings if f.severity == "warn"],
        kill_switch=kill_switch_engaged(config),
        live_sends=False,
        net_delta=net_delta(positions, greeks),
        cash_balance=None if balance is None else balance.cash_balance,
        derivative_buying_power=None if balance is None else balance.derivative_buying_power,
        used_derivative_buying_power=None
        if balance is None
        else balance.used_derivative_buying_power,
        net_liquidating_value=None if balance is None else balance.net_liquidating_value,
        bp_usage=None if balance is None else balance.bp_usage,
        empty=False,
    )


def default_store(config: DeskConfig) -> BookStore:
    Path(config.db_path).parent.mkdir(parents=True, exist_ok=True)
    return BookStore(config.db_path)
