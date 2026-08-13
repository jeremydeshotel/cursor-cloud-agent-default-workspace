from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from tastydesk.campaign.graph import position_credit_captured
from tastydesk.config import DeskConfig
from tastydesk.db.models import (
    BalanceRow,
    Finding,
    GreeksRow,
    MetricsRow,
    OptionMetaRow,
    PositionRow,
    TicketDraft,
    TradingStatusRow,
)
from tastydesk.gateway.killswitch import kill_switch_engaged
from tastydesk.occ import parse_occ
from tastydesk.risk import rules


@dataclass
class RiskContext:
    account_number: str
    positions: list[PositionRow]
    config: DeskConfig
    balance: BalanceRow | None = None
    trading_status: TradingStatusRow | None = None
    option_meta: dict[str, OptionMetaRow] = field(default_factory=dict)
    greeks: dict[str, GreeksRow] = field(default_factory=dict)
    metrics: dict[str, MetricsRow] = field(default_factory=dict)
    margin_bp_by_underlying: dict[str, Decimal] = field(default_factory=dict)
    net_liq_peak: Decimal | None = None


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, str]] = set()
    out: list[Finding] = []
    for item in findings:
        key = (item.rule_id, item.severity, item.message)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def evaluate_open(ctx: RiskContext) -> list[Finding]:
    risk = ctx.config.risk
    out: list[Finding] = []
    out.extend(rules.rule_kill_switch(kill_switch_engaged(ctx.config)))
    out.extend(rules.rule_account_allowlist(ctx.account_number, ctx.config.account_id))
    out.extend(rules.rule_trading_status(ctx.trading_status))
    out.extend(rules.rule_bp_usage(ctx.balance, risk))
    if ctx.balance is not None:
        out.extend(
            rules.rule_net_liq_drawdown(
                ctx.balance.net_liquidating_value, ctx.net_liq_peak, risk
            )
        )

    shorts = rules.short_option_qty_by_underlying(ctx.positions)
    for underlying, qty in shorts.items():
        out.extend(
            rules.rule_max_contracts_underlying(qty, Decimal("0"), underlying, risk)
        )

    if ctx.balance is not None:
        deriv = ctx.balance.derivative_buying_power
        sector_bp: dict[str, Decimal] = {}
        for underlying, bp in ctx.margin_bp_by_underlying.items():
            out.extend(rules.rule_concentration_underlying(underlying, bp, deriv, risk))
            sector = ctx.config.sectors.get(underlying.upper())
            if sector:
                sector_bp[sector] = sector_bp.get(sector, Decimal("0")) + bp
            else:
                out.extend(
                    rules.rule_concentration_sector(
                        underlying, bp, deriv, None, risk
                    )
                )
        for sector, bp in sector_bp.items():
            out.extend(
                rules.rule_concentration_sector(sector, bp, deriv, sector, risk)
            )

    for pos in ctx.positions:
        if pos.instrument_type != "Equity Option":
            continue
        meta = ctx.option_meta.get(pos.symbol)
        parsed = parse_occ(pos.symbol)
        dte = meta.days_to_expiration if meta else None
        if dte is None and parsed is not None:
            dte = (parsed.expiration - date.today()).days
        out.extend(rules.rule_dte_manage(meta, risk, parsed_dte=dte))
        greek = ctx.greeks.get(pos.symbol)
        if pos.is_short:
            out.extend(rules.rule_short_delta(greek.delta if greek else None, risk))
            out.extend(rules.rule_credit_captured(position_credit_captured(pos), risk))
        metrics = ctx.metrics.get(pos.underlying_symbol)
        out.extend(rules.rule_earnings_blackout(metrics, risk, on_open_position=True))
        out.extend(rules.rule_liquidity(metrics, risk, entry=False))
        cash_settled = bool(meta and "cash" in meta.settlement_type.lower())
        out.extend(rules.rule_index_vs_equity(cash_settled, risk))
        out.extend(rules.rule_early_exercise_div(meta, metrics, pos, risk))

    return _dedupe(out)


def evaluate_ticket(ctx: RiskContext, ticket: TicketDraft) -> list[Finding]:
    risk = ctx.config.risk
    out: list[Finding] = []
    out.extend(evaluate_open(ctx))
    out.extend(rules.rule_plugin_allowlist(ticket.strategy_plugin, risk))
    out.extend(rules.rule_gateway_live_disabled())
    shorts = rules.short_option_qty_by_underlying(ctx.positions)
    current = shorts.get(ticket.underlying_symbol, Decimal("0"))
    out.extend(
        rules.rule_max_contracts_underlying(
            current, ticket.short_qty, ticket.underlying_symbol, risk
        )
    )
    out.extend(rules.rule_max_notional(ticket.notional, risk))
    if ticket.intent == "open":
        out.extend(rules.rule_dte_entry(ticket.dte, ticket.strategy_plugin, risk))
        out.extend(rules.rule_short_delta_entry(ticket.short_delta, risk))
        metrics = ctx.metrics.get(ticket.underlying_symbol)
        out.extend(rules.rule_earnings_blackout(metrics, risk, on_open_position=False))
        out.extend(rules.rule_liquidity(metrics, risk, entry=True))
        out.extend(rules.rule_iv_rank_entry(metrics, risk))
    out.extend(rules.rule_settlement_wheel(ticket.is_cash_settled, ticket.strategy_plugin))
    out.extend(rules.rule_index_vs_equity(ticket.is_cash_settled, risk))
    if ticket.strategy_plugin == "credit_spread":
        out.extend(rules.rule_defined_risk_max_loss(ticket.max_loss, risk))
    return _dedupe(out)


def has_hard_block(findings: list[Finding]) -> bool:
    return any(item.severity == "hard_block" for item in findings)
