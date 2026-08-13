from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from tastydesk.db.models import (
    BalanceRow,
    Finding,
    MetricsRow,
    OptionMetaRow,
    PositionRow,
    TicketDraft,
    TradingStatusRow,
    dec,
)
from tastydesk.occ import parse_occ
from tastydesk.risk.findings import finding


def _cfg(risk: dict[str, Any], *keys: str, default: Any = None) -> Any:
    cur: Any = risk
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _today() -> date:
    return datetime.now(timezone.utc).date()


def short_option_qty_by_underlying(positions: list[PositionRow]) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for pos in positions:
        if pos.instrument_type != "Equity Option" or not pos.is_short:
            continue
        totals[pos.underlying_symbol] = totals.get(pos.underlying_symbol, Decimal("0")) + abs(
            pos.quantity
        )
    return totals


def rule_kill_switch(engaged: bool) -> list[Finding]:
    if not engaged:
        return []
    return [
        finding(
            "kill_switch",
            "hard_block",
            "Kill switch is engaged. New risk-increasing tickets are blocked.",
            inputs={"kill_switch": True},
            threshold=True,
            actual=True,
        )
    ]


def rule_account_allowlist(account_number: str, configured: str) -> list[Finding]:
    if not configured or account_number == configured:
        return []
    return [
        finding(
            "account_allowlist",
            "hard_block",
            "Snapshot account is not the configured desk account.",
            inputs={"account_number": account_number, "configured": configured},
            threshold=configured,
            actual=account_number,
        )
    ]


def rule_trading_status(status: TradingStatusRow | None) -> list[Finding]:
    if status is None:
        return []
    out: list[Finding] = []
    if status.is_frozen or status.is_closed:
        out.append(
            finding(
                "trading_status",
                "hard_block",
                "Account is frozen or closed.",
                inputs={"is_frozen": status.is_frozen, "is_closed": status.is_closed},
                threshold=False,
                actual=True,
            )
        )
    if status.is_closing_only:
        out.append(
            finding(
                "trading_status",
                "hard_block",
                "Account is closing-only; sell-to-open is blocked.",
                inputs={"is_closing_only": True},
                threshold=False,
                actual=True,
            )
        )
    return out


def rule_dte_manage(
    option: OptionMetaRow | None,
    risk: dict[str, Any],
    *,
    parsed_dte: int | None = None,
) -> list[Finding]:
    dte = option.days_to_expiration if option is not None else parsed_dte
    if dte is None:
        return [
            finding(
                "dte_manage",
                "hard_block",
                "DTE unavailable; fail closed.",
                inputs={},
                threshold=_cfg(risk, "manage", "dte_hard", default=7),
                actual="data_unavailable:dte_manage",
            )
        ]
    hard = int(_cfg(risk, "manage", "dte_hard", default=7))
    warn = int(_cfg(risk, "manage", "dte_warn", default=21))
    if dte <= hard:
        return [
            finding(
                "dte_manage",
                "hard_block",
                f"DTE {dte} is at or below the hard management floor.",
                inputs={"dte": dte},
                threshold=hard,
                actual=dte,
            )
        ]
    if dte <= warn:
        return [
            finding(
                "dte_manage",
                "warn",
                f"DTE {dte} is inside the management warning window.",
                inputs={"dte": dte},
                threshold=warn,
                actual=dte,
            )
        ]
    return []


def rule_short_delta(delta: Decimal | None, risk: dict[str, Any]) -> list[Finding]:
    if delta is None:
        return []
    abs_delta = abs(delta)
    challenge = dec(_cfg(risk, "manage", "delta_challenge", default="0.40"))
    warn = dec(_cfg(risk, "manage", "delta_warn", default="0.25"))
    if abs_delta >= challenge:
        return [
            finding(
                "short_delta",
                "warn",
                "Short delta is in the challenged zone.",
                inputs={"abs_delta": str(abs_delta)},
                threshold=str(challenge),
                actual=str(abs_delta),
            )
        ]
    if abs_delta >= warn:
        return [
            finding(
                "short_delta",
                "warn",
                "Short delta is above the management warning.",
                inputs={"abs_delta": str(abs_delta)},
                threshold=str(warn),
                actual=str(abs_delta),
            )
        ]
    return []


def rule_credit_captured(captured: Decimal | None, risk: dict[str, Any]) -> list[Finding]:
    if captured is None:
        return []
    threshold = dec(_cfg(risk, "manage", "close_warn", default="0.50"))
    if captured >= threshold:
        return [
            finding(
                "credit_captured",
                "warn",
                "Premium captured is at or above the close warning.",
                inputs={"credit_captured_pct": str(captured)},
                threshold=str(threshold),
                actual=str(captured),
            )
        ]
    return []


def rule_bp_usage(balance: BalanceRow | None, risk: dict[str, Any]) -> list[Finding]:
    if balance is None or balance.bp_usage is None:
        return []
    usage = balance.bp_usage
    hard = dec(_cfg(risk, "bp_hard", default="0.70"))
    warn = dec(_cfg(risk, "bp_warn", default="0.50"))
    if usage >= hard:
        return [
            finding(
                "bp_usage",
                "hard_block",
                "Buying-power usage is at or above the hard cap.",
                inputs={"bp_usage": str(usage)},
                threshold=str(hard),
                actual=str(usage),
            )
        ]
    if usage >= warn:
        return [
            finding(
                "bp_usage",
                "warn",
                "Buying-power usage is at or above the warning cap.",
                inputs={"bp_usage": str(usage)},
                threshold=str(warn),
                actual=str(usage),
            )
        ]
    return []


def rule_max_contracts_underlying(
    current_short: Decimal,
    additional: Decimal,
    underlying: str,
    risk: dict[str, Any],
) -> list[Finding]:
    cap = dec(_cfg(risk, "max_contracts_per_underlying", default="4"))
    total = current_short + additional
    if total > cap:
        return [
            finding(
                "max_contracts_underlying",
                "hard_block",
                f"Would exceed {cap} short contracts in {underlying}.",
                inputs={
                    "underlying": underlying,
                    "current_short": str(current_short),
                    "additional": str(additional),
                },
                threshold=str(cap),
                actual=str(total),
            )
        ]
    if current_short >= cap:
        return [
            finding(
                "max_contracts_underlying",
                "hard_block",
                f"{underlying} is already at the {cap}-contract short cap.",
                inputs={"underlying": underlying, "current_short": str(current_short)},
                threshold=str(cap),
                actual=str(current_short),
            )
        ]
    return []


def rule_max_notional(notional: Decimal, risk: dict[str, Any]) -> list[Finding]:
    cap = dec(_cfg(risk, "max_notional_per_order", default="50000"))
    if notional > cap:
        return [
            finding(
                "max_notional_order",
                "hard_block",
                "Ticket notional is above the per-order cap.",
                inputs={"notional": str(notional)},
                threshold=str(cap),
                actual=str(notional),
            )
        ]
    return []


def rule_plugin_allowlist(plugin: str, risk: dict[str, Any]) -> list[Finding]:
    allowed = list(_cfg(risk, "plugins", default=["short_put", "wheel", "credit_spread", "pmcc"]))
    if plugin in allowed:
        return []
    return [
        finding(
            "plugin_allowlist",
            "hard_block",
            "Strategy plugin is not on the allowlist.",
            inputs={"plugin": plugin},
            threshold=allowed,
            actual=plugin,
        )
    ]


def rule_earnings_blackout(
    metrics: MetricsRow | None,
    risk: dict[str, Any],
    *,
    on_open_position: bool,
) -> list[Finding]:
    if metrics is None or metrics.earnings_expected_report_date is None:
        if on_open_position:
            return []
        return [
            finding(
                "earnings_blackout",
                "hard_block",
                "Earnings date unavailable; fail closed on entry.",
                inputs={},
                threshold=_cfg(risk, "earnings_blackout_days", default=7),
                actual="data_unavailable:earnings_blackout",
            )
        ]
    days = int(_cfg(risk, "earnings_blackout_days", default=7))
    remaining = (metrics.earnings_expected_report_date - _today()).days
    if 0 <= remaining <= days:
        severity = "warn" if on_open_position else "hard_block"
        return [
            finding(
                "earnings_blackout",
                severity,
                "Expected earnings report is inside the blackout window.",
                inputs={"expected_report_date": str(metrics.earnings_expected_report_date)},
                threshold=days,
                actual=remaining,
            )
        ]
    return []


def rule_liquidity(metrics: MetricsRow | None, risk: dict[str, Any], *, entry: bool) -> list[Finding]:
    minimum = int(_cfg(risk, "min_liquidity_rating", default=2))
    if metrics is None or metrics.liquidity_rating is None:
        if entry:
            return [
                finding(
                    "liquidity",
                    "hard_block",
                    "Liquidity rating unavailable; fail closed on entry.",
                    inputs={},
                    threshold=minimum,
                    actual="data_unavailable:liquidity",
                )
            ]
        return []
    if metrics.liquidity_rating < minimum:
        return [
            finding(
                "liquidity",
                "hard_block" if entry else "warn",
                "Liquidity rating is below the configured floor.",
                inputs={"liquidity_rating": metrics.liquidity_rating},
                threshold=minimum,
                actual=metrics.liquidity_rating,
            )
        ]
    return []


def rule_iv_rank_entry(metrics: MetricsRow | None, risk: dict[str, Any]) -> list[Finding]:
    if metrics is None or metrics.tw_implied_volatility_index_rank is None:
        return []
    minimum = dec(_cfg(risk, "iv_rank_min", default="0.30"))
    if metrics.tw_implied_volatility_index_rank < minimum:
        return [
            finding(
                "iv_rank_entry",
                "warn",
                "IV rank is below the entry warning.",
                inputs={"iv_rank": str(metrics.tw_implied_volatility_index_rank)},
                threshold=str(minimum),
                actual=str(metrics.tw_implied_volatility_index_rank),
            )
        ]
    return []


def rule_concentration_underlying(
    underlying: str,
    underlying_bp: Decimal,
    derivative_bp: Decimal,
    risk: dict[str, Any],
) -> list[Finding]:
    if derivative_bp == 0:
        return []
    pct = abs(underlying_bp) / abs(derivative_bp)
    cap = dec(_cfg(risk, "max_underlying_bp_pct", default="0.15"))
    if pct > cap:
        return [
            finding(
                "concentration_underlying_bp",
                "hard_block",
                f"{underlying} buying-power share is above the cap.",
                inputs={"underlying": underlying, "pct": str(pct)},
                threshold=str(cap),
                actual=str(pct),
            )
        ]
    return []


def rule_concentration_sector(
    underlying: str,
    sector_bp: Decimal,
    derivative_bp: Decimal,
    sector: str | None,
    risk: dict[str, Any],
) -> list[Finding]:
    if derivative_bp == 0:
        return []
    pct = abs(sector_bp) / abs(derivative_bp)
    cap = dec(_cfg(risk, "max_sector_bp_pct", default="0.25"))
    if sector is None:
        return [
            finding(
                "concentration_sector_bp",
                "warn",
                f"{underlying} has no sector mapping.",
                inputs={"underlying": underlying},
                threshold=str(cap),
                actual="unmapped",
            )
        ]
    if pct > cap:
        return [
            finding(
                "concentration_sector_bp",
                "hard_block",
                f"Sector {sector} buying-power share is above the cap.",
                inputs={"sector": sector, "pct": str(pct)},
                threshold=str(cap),
                actual=str(pct),
            )
        ]
    return []


def rule_net_liq_drawdown(
    net_liq_now: Decimal,
    peak: Decimal | None,
    risk: dict[str, Any],
) -> list[Finding]:
    if peak is None or peak == 0:
        return []
    dd = (peak - net_liq_now) / peak
    hard = dec(_cfg(risk, "dd_hard", default="0.15"))
    warn = dec(_cfg(risk, "dd_warn", default="0.10"))
    if dd >= hard:
        return [
            finding(
                "net_liq_drawdown",
                "hard_block",
                "Net liq drawdown is at or above the hard cap.",
                inputs={"peak": str(peak), "now": str(net_liq_now)},
                threshold=str(hard),
                actual=str(dd),
            )
        ]
    if dd >= warn:
        return [
            finding(
                "net_liq_drawdown",
                "warn",
                "Net liq drawdown is at or above the warning cap.",
                inputs={"peak": str(peak), "now": str(net_liq_now)},
                threshold=str(warn),
                actual=str(dd),
            )
        ]
    return []


def rule_settlement_wheel(is_cash_settled: bool, plugin: str) -> list[Finding]:
    if plugin == "wheel" and is_cash_settled:
        return [
            finding(
                "settlement_wheel",
                "hard_block",
                "Wheel plugin cannot take cash-settled index assignment.",
                inputs={"plugin": plugin, "cash_settled": True},
                threshold="equity-style",
                actual="cash-settled",
            )
        ]
    return []


def rule_index_vs_equity(is_cash_settled: bool, risk: dict[str, Any]) -> list[Finding]:
    if not is_cash_settled:
        return []
    if _cfg(risk, "allow_cash_settled_premium", default=True):
        return [
            finding(
                "index_vs_equity",
                "warn",
                "Cash-settled option: no share assignment path.",
                inputs={"cash_settled": True},
                threshold=False,
                actual=True,
            )
        ]
    return [
        finding(
            "index_vs_equity",
            "hard_block",
            "Cash-settled premium is disabled in config.",
            inputs={"cash_settled": True},
            threshold=False,
            actual=True,
        )
    ]


def rule_early_exercise_div(
    option: OptionMetaRow | None,
    metrics: MetricsRow | None,
    pos: PositionRow,
    risk: dict[str, Any],
) -> list[Finding]:
    parsed = parse_occ(pos.symbol)
    is_short_call = pos.is_short and (
        (option is not None and option.option_type in {"C", "CALL", "Call"})
        or (parsed is not None and parsed.is_call)
    )
    if not is_short_call or metrics is None or metrics.dividend_ex_date is None:
        return []
    days = int(_cfg(risk, "div_ex_warn_days", default=2))
    remaining = (metrics.dividend_ex_date - _today()).days
    american = option is None or option.exercise_style.lower().startswith("american")
    if american and 0 <= remaining <= days:
        return [
            finding(
                "early_exercise_div",
                "warn",
                "Short call is near an ex-dividend date (early exercise risk).",
                inputs={"dividend_ex_date": str(metrics.dividend_ex_date)},
                threshold=days,
                actual=remaining,
            )
        ]
    return []


def rule_gateway_live_disabled() -> list[Finding]:
    return [
        finding(
            "gateway_live_disabled",
            "hard_block",
            "Live sends are off. Live placement is unreachable in this build.",
            inputs={"live_sends": False},
            threshold=False,
            actual=False,
        )
    ]


def rule_defined_risk_max_loss(max_loss: Decimal | None, risk: dict[str, Any]) -> list[Finding]:
    if max_loss is None:
        return []
    cap = dec(_cfg(risk, "credit_spread", "max_loss_per_contract", default="500"))
    if max_loss > cap:
        return [
            finding(
                "defined_risk_max_loss",
                "hard_block",
                "Defined-risk max loss per contract is above the cap.",
                inputs={"max_loss": str(max_loss)},
                threshold=str(cap),
                actual=str(max_loss),
            )
        ]
    return []


def rule_dte_entry(dte: int | None, plugin: str, risk: dict[str, Any]) -> list[Finding]:
    if dte is None:
        return [
            finding(
                "dte_entry",
                "hard_block",
                "DTE unavailable; fail closed on entry.",
                inputs={"plugin": plugin},
                threshold=_cfg(risk, "short_premium", "dte_min", default=21),
                actual="data_unavailable:dte_entry",
            )
        ]
    if plugin == "pmcc":
        minimum = int(_cfg(risk, "pmcc", "long_dte_min", default=300))
        if dte < minimum:
            return [
                finding(
                    "dte_entry",
                    "hard_block",
                    "PMCC long-leg DTE is below the floor.",
                    inputs={"dte": dte},
                    threshold=minimum,
                    actual=dte,
                )
            ]
        return []
    minimum = int(_cfg(risk, "short_premium", "dte_min", default=21))
    maximum = int(_cfg(risk, "short_premium", "dte_max", default=45))
    if dte < minimum or dte > maximum:
        return [
            finding(
                "dte_entry",
                "hard_block",
                "Entry DTE is outside the short-premium band.",
                inputs={"dte": dte},
                threshold=f"{minimum}-{maximum}",
                actual=dte,
            )
        ]
    return []


def rule_short_delta_entry(delta: Decimal | None, risk: dict[str, Any]) -> list[Finding]:
    if delta is None:
        return [
            finding(
                "short_delta",
                "hard_block",
                "Delta unavailable; fail closed on entry.",
                inputs={},
                threshold=_cfg(risk, "short_premium", "delta_max", default="0.30"),
                actual="data_unavailable:short_delta",
            )
        ]
    cap = dec(_cfg(risk, "short_premium", "delta_max", default="0.30"))
    if abs(delta) > cap:
        return [
            finding(
                "short_delta",
                "hard_block",
                "Short delta is above the entry cap.",
                inputs={"abs_delta": str(abs(delta))},
                threshold=str(cap),
                actual=str(abs(delta)),
            )
        ]
    return []
