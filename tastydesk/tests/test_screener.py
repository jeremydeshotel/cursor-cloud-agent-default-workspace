from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from tastydesk.desk.state import default_store
from tastydesk.occ import format_occ
from tastydesk.screener.scan import PutCandidate, roc_estimate, rows_from_puts, scan_local, select_short_puts


def test_local_screener_labels_roc_as_estimate(config):
    store = default_store(config)
    rows = scan_local(config, store)
    assert rows
    assert all(row.roc_source == "local_estimate" for row in rows)
    spy = [row for row in rows if row.underlying_symbol == "SPY"]
    assert spy
    assert spy[0].iv_rank is not None
    assert spy[0].liquidity_rating is not None
    assert spy[0].dte is not None
    symbols = store.list_watchlist_symbols()
    assert "SPY" in symbols
    assert "QQQ" in symbols


def test_select_short_puts_respects_dte_and_delta(config):
    exp = date.today() + timedelta(days=35)
    keep = PutCandidate(
        underlying_symbol="SPY",
        option_symbol=format_occ("SPY", exp, "P", Decimal("520")),
        dte=35,
        strike=Decimal("520"),
        delta=Decimal("-0.22"),
        credit=Decimal("1.85"),
        bp_change=Decimal("-1500"),
    )
    too_soon = PutCandidate(
        underlying_symbol="SPY",
        option_symbol=format_occ("SPY", date.today() + timedelta(days=5), "P", Decimal("520")),
        dte=5,
        strike=Decimal("520"),
        delta=Decimal("-0.22"),
        credit=Decimal("0.40"),
    )
    too_delta = PutCandidate(
        underlying_symbol="SPY",
        option_symbol=format_occ("SPY", exp, "P", Decimal("540")),
        dte=35,
        strike=Decimal("540"),
        delta=Decimal("-0.45"),
        credit=Decimal("4.00"),
    )
    picked = select_short_puts([keep, too_soon, too_delta], config.risk)
    assert [p.option_symbol for p in picked] == [keep.option_symbol]
    rows = rows_from_puts([keep], config.risk)
    assert rows[0].roc_source == "buying_power_effect"
    assert rows[0].roc_estimate == Decimal("1.85") * Decimal("100") / Decimal("1500")


def test_roc_local_estimate_without_bp():
    roc, source = roc_estimate(Decimal("1.85"), Decimal("520"), None)
    assert source == "local_estimate"
    assert roc == Decimal("1.85") / Decimal("520")


def test_local_screener_labels_roc_as_estimate(config):
    store = default_store(config)
    rows = scan_local(config, store)
    assert rows
    assert all(row.roc_source == "local_estimate" for row in rows)
    spy = [row for row in rows if row.underlying_symbol == "SPY"]
    assert spy
    assert spy[0].iv_rank is not None
    assert spy[0].liquidity_rating is not None
    assert spy[0].dte is not None
    symbols = store.list_watchlist_symbols()
    assert "SPY" in symbols
    assert "QQQ" in symbols
