from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from tastydesk.campaign.reconstruct import reconstruct_campaigns
from tastydesk.db.models import TransactionRow
from tastydesk.desk.demo import demo_transactions


def txn(**kwargs) -> TransactionRow:
    base = dict(
        account_number="DEMO0001",
        transaction_type="Trade",
        transaction_sub_type="Trade",
        description="trade",
        net_value=Decimal("0"),
    )
    base.update(kwargs)
    return TransactionRow(**base)


def test_rolled_put_is_one_campaign():
    history = demo_transactions()[:3]
    camps = reconstruct_campaigns(history, roll_gap_days=3)
    aapl = [c for c in camps if c.underlying_symbol == "AAPL"]
    assert len(aapl) == 1
    camp = aapl[0]
    assert camp.strategy_plugin == "short_put"
    assert camp.status == "open"
    types = [e.event_type for e in camp.events]
    assert types[0] == "open"
    assert types.count("roll") == 2
    assert camp.realized_cash == Decimal("395")
    assert camp.opening_credit == Decimal("240")
    assert {e.transaction_id for e in camp.events} == {101, 102, 103}


def test_btc_without_roll_closes_campaign():
    history = [
        txn(
            id=1,
            executed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
            symbol="AAPL  260120P00180000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("1.00"),
            net_value=Decimal("100"),
        ),
        txn(
            id=2,
            executed_at=datetime(2026, 1, 5, tzinfo=timezone.utc),
            symbol="AAPL  260120P00180000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Buy to Close",
            quantity=Decimal("1"),
            price=Decimal("0.20"),
            net_value=Decimal("-20"),
        ),
    ]
    camps = reconstruct_campaigns(history, roll_gap_days=3)
    assert len(camps) == 1
    assert camps[0].status == "closed"
    assert camps[0].realized_cash == Decimal("80")
    assert camps[0].closed_at is not None


def test_assignment_converts_to_wheel():
    camps = reconstruct_campaigns(demo_transactions(), roll_gap_days=3)
    msft = [c for c in camps if c.underlying_symbol == "MSFT"]
    assert len(msft) == 1
    camp = msft[0]
    assert camp.strategy_plugin == "wheel"
    assert camp.status == "assigned"
    assert camp.shares_qty == Decimal("100")
    kinds = [e.event_type for e in camp.events]
    assert "assignment" in kinds
    assert "cc_open" in kinds
    assert camp.share_avg_price == Decimal("400")
    assert camp.effective_basis == Decimal("395.10")
    assert camp.realized_cash == Decimal("-39510")


def test_new_campaign_after_roll_gap():
    history = [
        txn(
            id=1,
            executed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
            symbol="AAPL  260120P00180000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("1.00"),
            net_value=Decimal("100"),
        ),
        txn(
            id=2,
            executed_at=datetime(2026, 1, 5, tzinfo=timezone.utc),
            symbol="AAPL  260120P00180000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Buy to Close",
            quantity=Decimal("1"),
            price=Decimal("0.20"),
            net_value=Decimal("-20"),
        ),
        txn(
            id=3,
            executed_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
            symbol="AAPL  260220P00180000",
            instrument_type="Equity Option",
            underlying_symbol="AAPL",
            action="Sell to Open",
            quantity=Decimal("1"),
            price=Decimal("1.10"),
            net_value=Decimal("110"),
        ),
    ]
    camps = reconstruct_campaigns(history, roll_gap_days=3)
    aapl = [c for c in camps if c.underlying_symbol == "AAPL"]
    assert len(aapl) == 2
    first, second = aapl
    assert first.status == "closed"
    assert first.closed_at is not None
    assert second.status == "open"
    assert second.opening_credit == Decimal("110")
