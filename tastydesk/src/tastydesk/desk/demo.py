from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from tastydesk.db.models import (
    BalanceRow,
    GreeksRow,
    MetricsRow,
    OptionMetaRow,
    PositionRow,
    QuoteRow,
    TradingStatusRow,
    TransactionRow,
)
from tastydesk.db.store import BookStore
from tastydesk.occ import format_occ, parse_occ

ACCOUNT = "DEMO0001"


def challenged_put_symbol() -> str:
    """QQQ short put with DTE ~15 so Phase 2 roll/DTE alerts have a fixture."""
    expiration = date.today() + timedelta(days=15)
    return format_occ("QQQ", expiration, "P", Decimal("470"))


def _ts(year: int, month: int, day: int, hour: int = 15) -> datetime:
    return datetime(year, month, day, hour, 0, 0, tzinfo=timezone.utc)


def demo_transactions() -> list[TransactionRow]:
    return [
        TransactionRow(
            id=101,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 6, 16),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Sold AAPL 7/17 put",
            net_value=Decimal("240"),
            symbol="AAPL  260717P00190000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("2.40"),
            order_id=9001,
        ),
        TransactionRow(
            id=102,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 7, 10, 14),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Bought to close AAPL 7/17 put",
            net_value=Decimal("-55"),
            symbol="AAPL  260717P00190000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Buy to Close",
            quantity=Decimal("1"),
            price=Decimal("0.55"),
            order_id=9002,
        ),
        TransactionRow(
            id=103,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 7, 10, 15),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Sold AAPL 9/4 put",
            net_value=Decimal("210"),
            symbol="AAPL  260904P00185000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("2.10"),
            order_id=9002,
        ),
        TransactionRow(
            id=201,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 5, 2),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Sold MSFT put",
            net_value=Decimal("310"),
            symbol="MSFT  260619P00400000",
            instrument_type="Equity Option",
            underlying_symbol="MSFT",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("3.10"),
            order_id=8001,
        ),
        TransactionRow(
            id=202,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 6, 20),
            transaction_type="Receive Deliver",
            transaction_sub_type="Assignment",
            description="Assigned MSFT shares",
            net_value=Decimal("-40000"),
            symbol="MSFT",
            instrument_type="Equity",
            underlying_symbol="MSFT",
            action="Buy",
            quantity=Decimal("100"),
            price=Decimal("400"),
            order_id=None,
        ),
        TransactionRow(
            id=203,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 7, 8),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Sold MSFT covered call",
            net_value=Decimal("180"),
            symbol="MSFT  260918C00420000",
            instrument_type="Equity Option",
            underlying_symbol="MSFT",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("1.80"),
            order_id=8003,
        ),
        TransactionRow(
            id=301,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 8, 4),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Sold NVDA puts",
            net_value=Decimal("1250"),
            symbol="NVDA  260911P00100000",
            instrument_type="Equity Option",
            underlying_symbol="NVDA",
            action="Sell to Open",
            quantity=Decimal("5"),
            price=Decimal("2.50"),
            order_id=7001,
        ),
        TransactionRow(
            id=401,
            account_number=ACCOUNT,
            executed_at=_ts(2026, 8, 1),
            transaction_type="Trade",
            transaction_sub_type="Trade",
            description="Sold QQQ challenged put",
            net_value=Decimal("420"),
            symbol=challenged_put_symbol(),
            instrument_type="Equity Option",
            underlying_symbol="QQQ",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("4.20"),
            order_id=6001,
        ),
    ]


def _meta(symbol: str, settlement: str = "Physical") -> OptionMetaRow:
    parsed = parse_occ(symbol)
    if parsed is None:
        raise ValueError(symbol)
    dte = (parsed.expiration - date.today()).days
    streamer = (
        f".{parsed.root}{parsed.expiration.strftime('%y%m%d')}"
        f"{parsed.option_type}{parsed.strike:g}"
    )
    return OptionMetaRow(
        symbol=symbol,
        strike_price=parsed.strike,
        expiration_date=parsed.expiration,
        days_to_expiration=dte,
        option_type=parsed.option_type,
        settlement_type=settlement,
        exercise_style="American",
        streamer_symbol=streamer,
        shares_per_contract=100,
    )


def demo_positions() -> list[PositionRow]:
    now = datetime.now(timezone.utc)
    return [
        PositionRow(
            account_number=ACCOUNT,
            symbol="AAPL  260904P00185000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            quantity=Decimal("1"),
            quantity_direction="Short",
            average_open_price=Decimal("2.10"),
            close_price=Decimal("0.95"),
            mark=Decimal("0.95"),
            mark_price=Decimal("0.95"),
            multiplier=Decimal("100"),
            cost_effect="Credit",
            realized_day_gain=Decimal("0"),
            realized_today=Decimal("0"),
            created_at=_ts(2026, 7, 10),
            updated_at=now,
        ),
        PositionRow(
            account_number=ACCOUNT,
            symbol="MSFT",
            instrument_type="Equity",
            underlying_symbol="MSFT",
            quantity=Decimal("100"),
            quantity_direction="Long",
            average_open_price=Decimal("400"),
            close_price=Decimal("412"),
            mark=Decimal("412"),
            mark_price=Decimal("412"),
            multiplier=Decimal("1"),
            cost_effect="Debit",
            realized_day_gain=Decimal("0"),
            realized_today=Decimal("0"),
            created_at=_ts(2026, 6, 20),
            updated_at=now,
        ),
        PositionRow(
            account_number=ACCOUNT,
            symbol="MSFT  260918C00420000",
            instrument_type="Equity Option",
            underlying_symbol="MSFT",
            quantity=Decimal("1"),
            quantity_direction="Short",
            average_open_price=Decimal("1.80"),
            close_price=Decimal("1.20"),
            mark=Decimal("1.20"),
            mark_price=Decimal("1.20"),
            multiplier=Decimal("100"),
            cost_effect="Credit",
            realized_day_gain=Decimal("0"),
            realized_today=Decimal("0"),
            created_at=_ts(2026, 7, 8),
            updated_at=now,
        ),
        PositionRow(
            account_number=ACCOUNT,
            symbol="NVDA  260911P00100000",
            instrument_type="Equity Option",
            underlying_symbol="NVDA",
            quantity=Decimal("5"),
            quantity_direction="Short",
            average_open_price=Decimal("2.50"),
            close_price=Decimal("2.05"),
            mark=Decimal("2.05"),
            mark_price=Decimal("2.05"),
            multiplier=Decimal("100"),
            cost_effect="Credit",
            realized_day_gain=Decimal("0"),
            realized_today=Decimal("0"),
            created_at=_ts(2026, 8, 4),
            updated_at=now,
        ),
        PositionRow(
            account_number=ACCOUNT,
            symbol=challenged_put_symbol(),
            instrument_type="Equity Option",
            underlying_symbol="QQQ",
            quantity=Decimal("1"),
            quantity_direction="Short",
            average_open_price=Decimal("4.20"),
            close_price=Decimal("6.10"),
            mark=Decimal("6.10"),
            mark_price=Decimal("6.10"),
            multiplier=Decimal("100"),
            cost_effect="Credit",
            realized_day_gain=Decimal("0"),
            realized_today=Decimal("0"),
            created_at=_ts(2026, 8, 1),
            updated_at=now,
        ),
    ]


def seed_demo(store: BookStore, roll_gap_days: int = 3) -> int:
    positions = demo_positions()
    option_meta = [
        _meta("AAPL  260904P00185000"),
        _meta("MSFT  260918C00420000"),
        _meta("NVDA  260911P00100000"),
        _meta(challenged_put_symbol()),
    ]
    qqq = challenged_put_symbol()
    greeks = [
        GreeksRow(
            symbol="AAPL  260904P00185000",
            streamer_symbol=".AAPL260904P185",
            delta=Decimal("-0.22"),
            gamma=Decimal("0.02"),
            theta=Decimal("-0.04"),
            vega=Decimal("0.11"),
            rho=Decimal("-0.03"),
            volatility=Decimal("0.28"),
            price=Decimal("0.95"),
        ),
        GreeksRow(
            symbol="MSFT  260918C00420000",
            streamer_symbol=".MSFT260918C420",
            delta=Decimal("0.25"),
            gamma=Decimal("0.01"),
            theta=Decimal("-0.03"),
            vega=Decimal("0.14"),
            rho=Decimal("0.04"),
            volatility=Decimal("0.22"),
            price=Decimal("1.20"),
        ),
        GreeksRow(
            symbol="NVDA  260911P00100000",
            streamer_symbol=".NVDA260911P100",
            delta=Decimal("-0.28"),
            gamma=Decimal("0.015"),
            theta=Decimal("-0.06"),
            vega=Decimal("0.18"),
            rho=Decimal("-0.04"),
            volatility=Decimal("0.41"),
            price=Decimal("2.05"),
        ),
        GreeksRow(
            symbol=qqq,
            streamer_symbol=".QQQchallengedP470",
            delta=Decimal("-0.42"),
            gamma=Decimal("0.02"),
            theta=Decimal("-0.08"),
            vega=Decimal("0.16"),
            rho=Decimal("-0.05"),
            volatility=Decimal("0.24"),
            price=Decimal("6.10"),
        ),
    ]
    quotes = [
        QuoteRow(symbol="AAPL  260904P00185000", bid=Decimal("0.93"), ask=Decimal("0.97"), mark=Decimal("0.95")),
        QuoteRow(symbol="MSFT  260918C00420000", bid=Decimal("1.18"), ask=Decimal("1.22"), mark=Decimal("1.20")),
        QuoteRow(symbol="NVDA  260911P00100000", bid=Decimal("2.00"), ask=Decimal("2.10"), mark=Decimal("2.05")),
        QuoteRow(symbol=qqq, bid=Decimal("6.00"), ask=Decimal("6.20"), mark=Decimal("6.10")),
        QuoteRow(symbol="AAPL", bid=Decimal("198"), ask=Decimal("198.2"), mark=Decimal("198.1")),
        QuoteRow(symbol="MSFT", bid=Decimal("411.8"), ask=Decimal("412.2"), mark=Decimal("412")),
        QuoteRow(symbol="NVDA", bid=Decimal("108"), ask=Decimal("108.3"), mark=Decimal("108.15")),
        QuoteRow(symbol="QQQ", bid=Decimal("468"), ask=Decimal("468.4"), mark=Decimal("468.2")),
    ]
    metrics = [
        MetricsRow(
            symbol="AAPL",
            tw_implied_volatility_index_rank=Decimal("0.42"),
            implied_volatility_percentile="0.55",
            liquidity_rating=4,
            beta=Decimal("1.1"),
            earnings_expected_report_date=date.today() + timedelta(days=40),
            dividend_ex_date=date.today() + timedelta(days=20),
        ),
        MetricsRow(
            symbol="MSFT",
            tw_implied_volatility_index_rank=Decimal("0.38"),
            implied_volatility_percentile="0.44",
            liquidity_rating=4,
            beta=Decimal("0.9"),
            earnings_expected_report_date=date.today() + timedelta(days=25),
            dividend_ex_date=date.today() + timedelta(days=1),
        ),
        MetricsRow(
            symbol="NVDA",
            tw_implied_volatility_index_rank=Decimal("0.61"),
            implied_volatility_percentile="0.70",
            liquidity_rating=3,
            beta=Decimal("1.6"),
            earnings_expected_report_date=date.today() + timedelta(days=50),
            dividend_ex_date=None,
        ),
        MetricsRow(
            symbol="QQQ",
            tw_implied_volatility_index_rank=Decimal("0.36"),
            implied_volatility_percentile="0.40",
            liquidity_rating=4,
            beta=Decimal("1.2"),
            earnings_expected_report_date=date.today() + timedelta(days=60),
            dividend_ex_date=None,
        ),
    ]
    balance = BalanceRow(
        account_number=ACCOUNT,
        cash_balance=Decimal("82000"),
        derivative_buying_power=Decimal("50000"),
        used_derivative_buying_power=Decimal("18500"),
        net_liquidating_value=Decimal("112000"),
        maintenance_excess=Decimal("31500"),
    )
    status = TradingStatusRow(
        account_number=ACCOUNT,
        is_frozen=False,
        is_closing_only=False,
        is_closed=False,
        short_calls_enabled=True,
        options_level="Defined Risk",
    )
    net_liq = [
        ("2026-07-13T20:00:00Z", Decimal("118000"), {}),
        ("2026-08-13T20:00:00Z", Decimal("112000"), {}),
    ]
    margin = [
        ("AAPL", Decimal("4200"), Decimal("4200"), {}),
        ("MSFT", Decimal("8000"), Decimal("8000"), {}),
        ("NVDA", Decimal("12000"), Decimal("12000"), {}),
        ("QQQ", Decimal("4800"), Decimal("4800"), {}),
    ]
    return store.replace_book(
        account_number=ACCOUNT,
        source="demo",
        positions=positions,
        balance=balance,
        trading_status=status,
        transactions=demo_transactions(),
        option_meta=option_meta,
        greeks=greeks,
        quotes=quotes,
        metrics=metrics,
        net_liq=net_liq,
        margin_entries=margin,
        roll_gap_days=roll_gap_days,
    )
