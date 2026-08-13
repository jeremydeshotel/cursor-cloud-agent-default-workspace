from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from tastydesk.campaign.graph import net_delta
from tastydesk.db.models import GreeksRow, PositionRow


def _pos(symbol: str, instrument: str, qty: str, direction: str, underlying: str) -> PositionRow:
    now = datetime.now(timezone.utc)
    return PositionRow(
        account_number="DEMO0001",
        symbol=symbol,
        instrument_type=instrument,
        underlying_symbol=underlying,
        quantity=Decimal(qty),
        quantity_direction=direction,
        average_open_price=Decimal("1"),
        close_price=Decimal("1"),
        mark=Decimal("1"),
        mark_price=Decimal("1"),
        multiplier=Decimal("100") if instrument == "Equity Option" else Decimal("1"),
        cost_effect="Credit" if direction == "Short" else "Debit",
        realized_day_gain=Decimal("0"),
        realized_today=Decimal("0"),
        created_at=now,
        updated_at=now,
    )


def test_net_delta_options_and_shares():
    put = _pos("AAPL  260904P00185000", "Equity Option", "1", "Short", "AAPL")
    shares = _pos("MSFT", "Equity", "100", "Long", "MSFT")
    greeks = {
        put.symbol: GreeksRow(
            symbol=put.symbol,
            streamer_symbol=".AAPL",
            delta=Decimal("-0.22"),
            gamma=None,
            theta=None,
            vega=None,
            rho=None,
            volatility=None,
            price=Decimal("0.95"),
        )
    }
    # short 1 put: delta * 100 * (-1) = (-0.22)*100*(-1) = 22
    # long 100 shares: +100
    assert net_delta([put, shares], greeks) == Decimal("122")
