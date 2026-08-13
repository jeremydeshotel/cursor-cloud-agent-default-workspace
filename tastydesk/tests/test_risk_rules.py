from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from tastydesk.db.models import (
    BalanceRow,
    GreeksRow,
    MetricsRow,
    OptionMetaRow,
    PositionRow,
    TicketDraft,
    TradingStatusRow,
)
from tastydesk.desk.demo import seed_demo
from tastydesk.db.store import BookStore
from tastydesk.gateway.killswitch import kill_switch_engaged
from tastydesk.risk.engine import RiskContext, evaluate_open, evaluate_ticket, has_hard_block


def _pos(symbol: str, underlying: str, qty: str, direction: str = "Short") -> PositionRow:
    now = datetime.now(timezone.utc)
    return PositionRow(
        account_number="DEMO0001",
        symbol=symbol,
        instrument_type="Equity Option",
        underlying_symbol=underlying,
        quantity=Decimal(qty),
        quantity_direction=direction,
        average_open_price=Decimal("1.50"),
        close_price=Decimal("1.00"),
        mark=Decimal("1.00"),
        mark_price=Decimal("1.00"),
        multiplier=Decimal("100"),
        cost_effect="Credit",
        realized_day_gain=Decimal("0"),
        realized_today=Decimal("0"),
        created_at=now,
        updated_at=now,
    )


def test_fifth_contract_same_name_hard_blocks(config):
    pos = _pos("AAPL  260904P00185000", "AAPL", "4")
    ctx = RiskContext(
        account_number="DEMO0001",
        positions=[pos],
        config=config,
        option_meta={
            pos.symbol: OptionMetaRow(
                symbol=pos.symbol,
                strike_price=Decimal("185"),
                expiration_date=date.today() + timedelta(days=30),
                days_to_expiration=30,
                option_type="P",
                settlement_type="Physical",
                exercise_style="American",
                streamer_symbol=".AAPL260904P185",
                shares_per_contract=100,
            )
        },
        greeks={
            pos.symbol: GreeksRow(
                symbol=pos.symbol,
                streamer_symbol=".AAPL260904P185",
                delta=Decimal("-0.20"),
                gamma=None,
                theta=None,
                vega=None,
                rho=None,
                volatility=None,
                price=Decimal("1.00"),
            )
        },
        metrics={
            "AAPL": MetricsRow(
                symbol="AAPL",
                tw_implied_volatility_index_rank=Decimal("0.5"),
                implied_volatility_percentile="0.5",
                liquidity_rating=4,
                beta=Decimal("1"),
                earnings_expected_report_date=date.today() + timedelta(days=40),
                dividend_ex_date=None,
            )
        },
    )
    ticket = TicketDraft(
        account_number="DEMO0001",
        strategy_plugin="short_put",
        intent="open",
        underlying_symbol="AAPL",
        short_qty=Decimal("1"),
        notional=Decimal("18500"),
        dte=30,
        short_delta=Decimal("-0.20"),
    )
    findings = evaluate_ticket(ctx, ticket)
    matches = [f for f in findings if f.rule_id == "max_contracts_underlying"]
    assert matches
    assert all(f.severity == "hard_block" for f in matches)
    assert has_hard_block(findings)


def test_open_book_five_contracts_hard_block(config):
    store = BookStore(config.db_path)
    seed_demo(store, roll_gap_days=config.roll_gap_days)
    book = store.load_snapshot(store.latest_snapshot_id())
    ctx = RiskContext(
        account_number=book["snapshot"]["account_number"],
        positions=book["positions"],
        config=config,
        balance=book["balance"],
        trading_status=book["trading_status"],
        option_meta=book["option_meta"],
        greeks=book["greeks"],
        metrics=book["metrics"],
        margin_bp_by_underlying=book["margin_bp_by_underlying"],
        net_liq_peak=book["net_liq_peak"],
    )
    findings = evaluate_open(ctx)
    nvda = [
        f
        for f in findings
        if f.rule_id == "max_contracts_underlying" and "NVDA" in f.message
    ]
    assert nvda
    assert nvda[0].severity == "hard_block"


def test_dte_hard_manage(config):
    pos = _pos("AAPL  260820P00185000", "AAPL", "1")
    ctx = RiskContext(
        account_number="DEMO0001",
        positions=[pos],
        config=config,
        option_meta={
            pos.symbol: OptionMetaRow(
                symbol=pos.symbol,
                strike_price=Decimal("185"),
                expiration_date=date.today() + timedelta(days=5),
                days_to_expiration=5,
                option_type="P",
                settlement_type="Physical",
                exercise_style="American",
                streamer_symbol=".AAPL260820P185",
                shares_per_contract=100,
            )
        },
    )
    findings = evaluate_open(ctx)
    dte = [f for f in findings if f.rule_id == "dte_manage"]
    assert dte and dte[0].severity == "hard_block"


def test_kill_switch_file(config, tmp_path, monkeypatch):
    kill = tmp_path / "kill.switch"
    kill.write_text("on\n", encoding="utf-8")
    config.kill_switch_path = kill
    assert kill_switch_engaged(config) is True
    ctx = RiskContext(account_number="DEMO0001", positions=[], config=config)
    findings = evaluate_open(ctx)
    assert any(f.rule_id == "kill_switch" and f.severity == "hard_block" for f in findings)


def test_earnings_blackout_blocks_entry(config):
    ctx = RiskContext(
        account_number="DEMO0001",
        positions=[],
        config=config,
        metrics={
            "AAPL": MetricsRow(
                symbol="AAPL",
                tw_implied_volatility_index_rank=Decimal("0.5"),
                implied_volatility_percentile="0.5",
                liquidity_rating=4,
                beta=Decimal("1"),
                earnings_expected_report_date=date.today() + timedelta(days=3),
                dividend_ex_date=None,
            )
        },
        balance=BalanceRow(
            account_number="DEMO0001",
            cash_balance=Decimal("100000"),
            derivative_buying_power=Decimal("50000"),
            used_derivative_buying_power=Decimal("1000"),
            net_liquidating_value=Decimal("100000"),
            maintenance_excess=Decimal("40000"),
        ),
        trading_status=TradingStatusRow(
            account_number="DEMO0001",
            is_frozen=False,
            is_closing_only=False,
            is_closed=False,
            short_calls_enabled=True,
        ),
    )
    ticket = TicketDraft(
        account_number="DEMO0001",
        strategy_plugin="short_put",
        intent="open",
        underlying_symbol="AAPL",
        short_qty=Decimal("1"),
        notional=Decimal("18500"),
        dte=30,
        short_delta=Decimal("-0.20"),
    )
    findings = evaluate_ticket(ctx, ticket)
    earn = [f for f in findings if f.rule_id == "earnings_blackout"]
    assert earn and earn[0].severity == "hard_block"
