from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

StrategyPlugin = Literal["short_put", "wheel", "credit_spread", "pmcc"]
CampaignStatus = Literal["open", "assigned", "closed"]
EventType = Literal[
    "open",
    "roll",
    "close",
    "assignment",
    "exercise",
    "cc_open",
    "cc_close",
    "dividend",
    "fee",
]
Severity = Literal["hard_block", "warn"]
InstrumentKind = Literal["Equity Option", "Equity"]
AlertKind = Literal["roll", "close", "assignment", "dte", "delta", "credit_captured"]
TicketIntent = Literal["open", "roll", "close", "cc_open", "cc_close"]
OrderKind = Literal["Limit", "Market"]
TimeInForce = Literal["Day", "GTC"]
LegAction = Literal["Buy to Open", "Buy to Close", "Sell to Open", "Sell to Close"]
DryRunStatus = Literal["not_run", "ok", "broker_rejected_dry_run"]
AnalystStance = Literal["prefer", "acceptable", "avoid"]


def dec(value: Any, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))


def parse_dt(value: str | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = value.replace("Z", "+00:00")
    return datetime.fromisoformat(text)


@dataclass
class PositionRow:
    account_number: str
    symbol: str
    instrument_type: str
    underlying_symbol: str
    quantity: Decimal
    quantity_direction: str
    average_open_price: Decimal
    close_price: Decimal
    mark: Decimal | None
    mark_price: Decimal | None
    multiplier: Decimal
    cost_effect: str
    realized_day_gain: Decimal
    realized_today: Decimal
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None
    raw_json: dict[str, Any] = field(default_factory=dict)

    @property
    def is_short(self) -> bool:
        return self.quantity_direction.lower() == "short"

    @property
    def signed_quantity(self) -> Decimal:
        qty = abs(self.quantity)
        return -qty if self.is_short else qty

    @property
    def display_mark(self) -> Decimal:
        if self.mark is not None:
            return self.mark
        if self.mark_price is not None:
            return self.mark_price
        return self.close_price


@dataclass
class BalanceRow:
    account_number: str
    cash_balance: Decimal
    derivative_buying_power: Decimal
    used_derivative_buying_power: Decimal
    net_liquidating_value: Decimal
    maintenance_excess: Decimal
    raw_json: dict[str, Any] = field(default_factory=dict)

    @property
    def bp_usage(self) -> Decimal | None:
        if self.derivative_buying_power == 0:
            return None
        return self.used_derivative_buying_power / self.derivative_buying_power


@dataclass
class TradingStatusRow:
    account_number: str
    is_frozen: bool
    is_closing_only: bool
    is_closed: bool
    short_calls_enabled: bool
    options_level: str | None = None
    raw_json: dict[str, Any] = field(default_factory=dict)


@dataclass
class TransactionRow:
    id: int
    account_number: str
    executed_at: datetime
    transaction_type: str
    transaction_sub_type: str
    description: str
    net_value: Decimal
    symbol: str | None = None
    instrument_type: str | None = None
    underlying_symbol: str | None = None
    action: str | None = None
    quantity: Decimal | None = None
    price: Decimal | None = None
    order_id: int | None = None
    raw_json: dict[str, Any] = field(default_factory=dict)


@dataclass
class CampaignRow:
    id: str
    account_number: str
    underlying_symbol: str
    strategy_plugin: StrategyPlugin
    status: CampaignStatus
    opened_at: datetime
    realized_cash: Decimal
    opening_credit: Decimal
    shares_qty: Decimal
    closed_at: datetime | None = None
    share_avg_price: Decimal | None = None
    effective_basis: Decimal | None = None
    events: list[CampaignEventRow] = field(default_factory=list)


@dataclass
class CampaignEventRow:
    campaign_id: str
    event_type: EventType
    net_value: Decimal
    executed_at: datetime
    transaction_id: int | None = None
    order_id: int | None = None
    symbol: str | None = None
    action: str | None = None
    quantity: Decimal | None = None
    price: Decimal | None = None


@dataclass
class OptionMetaRow:
    symbol: str
    strike_price: Decimal
    expiration_date: date
    days_to_expiration: int
    option_type: str
    settlement_type: str
    exercise_style: str
    streamer_symbol: str
    shares_per_contract: int


@dataclass
class GreeksRow:
    symbol: str
    streamer_symbol: str | None
    delta: Decimal | None
    gamma: Decimal | None
    theta: Decimal | None
    vega: Decimal | None
    rho: Decimal | None
    volatility: Decimal | None
    price: Decimal | None


@dataclass
class QuoteRow:
    symbol: str
    bid: Decimal | None
    ask: Decimal | None
    mark: Decimal | None


@dataclass
class MetricsRow:
    symbol: str
    tw_implied_volatility_index_rank: Decimal | None
    implied_volatility_percentile: str | None
    liquidity_rating: int | None
    beta: Decimal | None
    earnings_expected_report_date: date | None
    dividend_ex_date: date | None
    raw_json: dict[str, Any] = field(default_factory=dict)


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    message: str
    inputs: dict[str, Any]
    threshold: Any
    actual: Any


@dataclass
class TicketDraft:
    """Used by risk tests in Phase 1; not a live order."""

    account_number: str
    strategy_plugin: StrategyPlugin
    intent: str
    underlying_symbol: str
    short_qty: Decimal
    notional: Decimal
    dte: int | None = None
    short_delta: Decimal | None = None
    is_cash_settled: bool = False
    max_loss: Decimal | None = None


@dataclass
class AlertRow:
    id: str
    snapshot_id: int | None
    account_number: str
    kind: AlertKind
    severity: Severity
    message: str
    symbol: str | None = None
    underlying_symbol: str | None = None
    campaign_id: str | None = None
    inputs: dict[str, Any] = field(default_factory=dict)
    acked: bool = False
    created_at: datetime | None = None


@dataclass
class ScreenerRow:
    underlying_symbol: str
    roc_source: str
    option_symbol: str | None = None
    long_symbol: str | None = None
    strategy_plugin: StrategyPlugin | None = None
    dte: int | None = None
    delta: Decimal | None = None
    iv_rank: Decimal | None = None
    liquidity_rating: int | None = None
    earnings_expected_report_date: date | None = None
    credit: Decimal | None = None
    roc_estimate: Decimal | None = None
    scanned_at: datetime | None = None
    raw: dict[str, Any] = field(default_factory=dict)
