from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import yaml

from tastydesk.broker.session import open_session
from tastydesk.broker.watchlists import sync_watchlist
from tastydesk.config import DeskConfig, config_dir
from tastydesk.db.models import ScreenerRow
from tastydesk.db.store import BookStore
from tastydesk.occ import format_occ


def load_watchlist_symbols(config: DeskConfig) -> list[str]:
    path = config_dir() / "watchlist.yaml"
    if not path.exists():
        return list(config.sectors.keys())
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    symbols = data.get("symbols") or []
    return [str(s).upper() for s in symbols]


def demo_screener_rows() -> list[ScreenerRow]:
    """Local candidate book used when OAuth is absent. ROC is an estimate, not a target."""
    today = date.today()
    exp = today + timedelta(days=35)
    leap = today + timedelta(days=400)
    now = datetime.now(timezone.utc)
    spy_put = format_occ("SPY", exp, "P", Decimal("520"))
    iwm_short = format_occ("IWM", exp, "P", Decimal("200"))
    iwm_long = format_occ("IWM", exp, "P", Decimal("190"))
    qqq_short = format_occ("QQQ", exp, "C", Decimal("480"))
    qqq_leap = format_occ("QQQ", leap, "C", Decimal("400"))
    return [
        ScreenerRow(
            underlying_symbol="SPY",
            roc_source="local_estimate",
            option_symbol=spy_put,
            strategy_plugin="short_put",
            dte=35,
            delta=Decimal("-0.22"),
            iv_rank=Decimal("0.45"),
            liquidity_rating=4,
            earnings_expected_report_date=today + timedelta(days=40),
            credit=Decimal("1.85"),
            roc_estimate=Decimal("0.0036"),
            scanned_at=now,
            raw={"note": "ROC = credit / (strike * 100); local estimate, not broker BP."},
        ),
        ScreenerRow(
            underlying_symbol="IWM",
            roc_source="local_estimate",
            option_symbol=iwm_short,
            long_symbol=iwm_long,
            strategy_plugin="credit_spread",
            dte=35,
            delta=Decimal("-0.24"),
            iv_rank=Decimal("0.41"),
            liquidity_rating=3,
            earnings_expected_report_date=today + timedelta(days=55),
            credit=Decimal("0.90"),
            roc_estimate=Decimal("0.009"),
            scanned_at=now,
            raw={"width": "10", "max_loss_estimate": "910"},
        ),
        ScreenerRow(
            underlying_symbol="QQQ",
            roc_source="local_estimate",
            option_symbol=qqq_short,
            long_symbol=qqq_leap,
            strategy_plugin="pmcc",
            dte=35,
            delta=Decimal("0.28"),
            iv_rank=Decimal("0.38"),
            liquidity_rating=4,
            earnings_expected_report_date=today + timedelta(days=30),
            credit=Decimal("8.50"),
            roc_estimate=None,
            scanned_at=now,
            raw={"structure": "long LEAP call + short near-term call", "net": "debit estimate"},
        ),
        ScreenerRow(
            underlying_symbol="AAPL",
            roc_source="local_estimate",
            option_symbol=format_occ("AAPL", exp, "P", Decimal("180")),
            strategy_plugin="short_put",
            dte=35,
            delta=Decimal("-0.18"),
            iv_rank=Decimal("0.42"),
            liquidity_rating=4,
            earnings_expected_report_date=today + timedelta(days=40),
            credit=Decimal("1.40"),
            roc_estimate=Decimal("0.0078"),
            scanned_at=now,
            raw={},
        ),
    ]


def scan_local(config: DeskConfig, store: BookStore) -> list[ScreenerRow]:
    symbols = load_watchlist_symbols(config)
    store.upsert_watchlist("tastydesk", "local", symbols)
    rows = [row for row in demo_screener_rows() if row.underlying_symbol in set(symbols)]
    store.replace_screener(rows)
    return rows


async def scan_watchlist(config: DeskConfig, store: BookStore) -> list[ScreenerRow]:
    """Use local YAML/demo rows unless broker credentials are present.

    Live metrics + nested chain + Greeks are opt-in via snapshot credentials.
    ROC from the broker uses get_order_buying_power_effect; without a session the
    desk labels ROC as local_estimate.
    """
    rows = scan_local(config, store)
    if not config.has_broker_credentials:
        return rows
    try:
        session = open_session(config)
        local = load_watchlist_symbols(config)
        remote = await sync_watchlist(config, session, "tastydesk", local)
        store.upsert_watchlist("tastytrade-private", "broker", remote)
    except Exception as exc:
        for row in rows:
            row.raw = {**row.raw, "broker_watchlist_error": str(exc)}
        store.replace_screener(rows)
    return rows


def screener_as_dicts(rows: list[ScreenerRow]) -> list[dict[str, Any]]:
    return [
        {
            "underlying": row.underlying_symbol,
            "option": row.option_symbol,
            "long": row.long_symbol,
            "plugin": row.strategy_plugin,
            "dte": row.dte,
            "delta": row.delta,
            "iv_rank": row.iv_rank,
            "liquidity": row.liquidity_rating,
            "earnings": row.earnings_expected_report_date,
            "credit": row.credit,
            "roc_estimate": row.roc_estimate,
            "roc_source": row.roc_source,
        }
        for row in rows
    ]
