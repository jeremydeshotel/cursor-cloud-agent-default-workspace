from __future__ import annotations

import asyncio

from tastydesk.desk.demo import challenged_put_symbol, seed_demo
from tastydesk.desk.refresh import refresh_derived
from tastydesk.desk.state import default_store


def test_challenged_put_creates_warn_alert_without_order(config):
    store = default_store(config)
    seed_demo(store, roll_gap_days=config.roll_gap_days)
    counts = asyncio.run(refresh_derived(config, store))
    assert counts["alerts"] > 0
    alerts = store.list_alerts()
    symbol = challenged_put_symbol()
    qqq = [a for a in alerts if a.symbol == symbol or a.underlying_symbol == "QQQ"]
    roll = [a for a in qqq if a.kind == "roll"]
    assert roll
    assert all(a.severity == "warn" for a in roll)
    assert any(a.kind == "delta" for a in qqq)
    assert any(a.kind == "dte" for a in qqq)
    aapl_close = [
        a for a in alerts if a.kind == "close" and a.underlying_symbol == "AAPL"
    ]
    assert aapl_close
    assert all(row["broker_order_id"] is None for row in store.list_audit())
    assert all(row["dry_run"] is True for row in store.list_audit())
    assert not any(row["action"] == "place_live" for row in store.list_audit())
