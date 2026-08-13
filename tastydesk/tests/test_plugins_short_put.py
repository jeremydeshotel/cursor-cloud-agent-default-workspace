from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from tastydesk.db.models import GreeksRow, OptionMetaRow, PositionRow
from tastydesk.desk.demo import challenged_put_symbol
from tastydesk.occ import format_occ, parse_occ
from tastydesk.plugins.base import ManageContext
from tastydesk.plugins.short_put import ShortPutPlugin


def _put(symbol: str, mark: str, avg: str) -> PositionRow:
    now = datetime.now(timezone.utc)
    return PositionRow(
        account_number="DEMO0001",
        symbol=symbol,
        instrument_type="Equity Option",
        underlying_symbol=parse_occ(symbol).root if parse_occ(symbol) else "QQQ",
        quantity=Decimal("1"),
        quantity_direction="Short",
        average_open_price=Decimal(avg),
        close_price=Decimal(mark),
        mark=Decimal(mark),
        mark_price=Decimal(mark),
        multiplier=Decimal("100"),
        cost_effect="Credit",
        realized_day_gain=Decimal("0"),
        realized_today=Decimal("0"),
        created_at=now,
        updated_at=now,
    )


def _ctx(pos: PositionRow, delta: str, dte: int, captured: Decimal | None = None) -> ManageContext:
    parsed = parse_occ(pos.symbol)
    expiration = parsed.expiration if parsed else date.today() + timedelta(days=dte)
    meta = OptionMetaRow(
        symbol=pos.symbol,
        strike_price=parsed.strike if parsed else Decimal("470"),
        expiration_date=expiration,
        days_to_expiration=dte,
        option_type="P",
        settlement_type="Physical",
        exercise_style="American",
        streamer_symbol=".x",
        shares_per_contract=100,
    )
    return ManageContext(
        account_number="DEMO0001",
        position=pos,
        campaign=None,
        meta=meta,
        greeks=GreeksRow(
            symbol=pos.symbol,
            streamer_symbol=".x",
            delta=Decimal(delta),
            gamma=None,
            theta=None,
            vega=None,
            rho=None,
            volatility=None,
            price=pos.display_mark,
        ),
        quote=None,
        metrics=None,
        captured=captured,
        dte=dte,
        plugin_cfg={},
        risk_cfg={
            "manage": {"close_warn": "0.50", "delta_challenge": "0.40", "dte_warn": 21}
        },
    )


def test_challenged_put_proposes_roll():
    symbol = challenged_put_symbol()
    plugin = ShortPutPlugin()
    tickets = plugin.manage(_ctx(_put(symbol, "6.10", "4.20"), "-0.42", 15, Decimal("0")))
    assert len(tickets) == 1
    ticket = tickets[0]
    assert ticket.intent == "roll"
    assert ticket.legs[0].action == "Buy to Close"
    assert ticket.legs[1].action == "Sell to Open"
    assert ticket.legs[0].symbol == symbol
    assert ticket.legs[1].symbol != symbol


def test_captured_premium_proposes_close():
    symbol = format_occ("AAPL", date.today() + timedelta(days=30), "P", Decimal("185"))
    plugin = ShortPutPlugin()
    tickets = plugin.manage(_ctx(_put(symbol, "0.95", "2.10"), "-0.22", 30, Decimal("0.55")))
    assert len(tickets) == 1
    assert tickets[0].intent == "close"
    assert tickets[0].legs[0].action == "Buy to Close"
