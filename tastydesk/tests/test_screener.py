from __future__ import annotations

from tastydesk.desk.state import default_store
from tastydesk.screener.scan import scan_local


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
