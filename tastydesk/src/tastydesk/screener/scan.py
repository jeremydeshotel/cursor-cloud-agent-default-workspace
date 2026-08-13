from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import yaml
from tastytrade.metrics import get_market_metrics
from tastytrade.session import Session

from tastydesk.broker.instruments import fetch_nested_chain
from tastydesk.broker.session import open_session
from tastydesk.broker.watchlists import sync_watchlist
from tastydesk.config import DeskConfig, config_dir
from tastydesk.db.models import ScreenerRow
from tastydesk.db.store import BookStore
from tastydesk.occ import format_occ, parse_occ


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


@dataclass
class PutCandidate:
    underlying_symbol: str
    option_symbol: str
    dte: int
    strike: Decimal
    delta: Decimal | None = None
    credit: Decimal | None = None
    iv_rank: Decimal | None = None
    liquidity_rating: int | None = None
    earnings_expected_report_date: date | None = None
    bp_change: Decimal | None = None


def roc_estimate(
    credit: Decimal | None,
    strike: Decimal,
    bp_change: Decimal | None,
) -> tuple[Decimal | None, str]:
    """ROC is a process ratio (credit vs BP or strike), not a return target."""
    if credit is None:
        return None, "local_estimate"
    if bp_change is not None and bp_change != 0:
        cash_credit = abs(credit) * Decimal("100")
        return cash_credit / abs(bp_change), "buying_power_effect"
    if strike == 0:
        return None, "local_estimate"
    return abs(credit) / strike, "local_estimate"


def select_short_puts(candidates: list[PutCandidate], risk: dict[str, Any]) -> list[PutCandidate]:
    band = risk.get("short_premium") if isinstance(risk.get("short_premium"), dict) else {}
    dte_min = int(band.get("dte_min", 21))
    dte_max = int(band.get("dte_max", 45))
    delta_max = Decimal(str(band.get("delta_max", "0.30")))
    out: list[PutCandidate] = []
    for item in candidates:
        if item.dte < dte_min or item.dte > dte_max:
            continue
        parsed = parse_occ(item.option_symbol)
        if parsed is None or not parsed.is_put:
            continue
        if item.delta is not None and abs(item.delta) > delta_max:
            continue
        out.append(item)
    return out


def rows_from_puts(candidates: list[PutCandidate], risk: dict[str, Any]) -> list[ScreenerRow]:
    now = datetime.now(timezone.utc)
    rows: list[ScreenerRow] = []
    for item in select_short_puts(candidates, risk):
        roc, source = roc_estimate(item.credit, item.strike, item.bp_change)
        rows.append(
            ScreenerRow(
                underlying_symbol=item.underlying_symbol,
                roc_source=source,
                option_symbol=item.option_symbol,
                strategy_plugin="short_put",
                dte=item.dte,
                delta=item.delta,
                iv_rank=item.iv_rank,
                liquidity_rating=item.liquidity_rating,
                earnings_expected_report_date=item.earnings_expected_report_date,
                credit=item.credit,
                roc_estimate=roc,
                scanned_at=now,
                raw={
                    "strike": str(item.strike),
                    "bp_change": None if item.bp_change is None else str(item.bp_change),
                },
            )
        )
    return rows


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
        live_rows = await _scan_live(config, session, remote or local)
        if live_rows:
            store.replace_screener(live_rows)
            return live_rows
    except Exception as exc:
        for row in rows:
            row.raw = {**row.raw, "broker_watchlist_error": str(exc)}
        store.replace_screener(rows)
    return rows


async def _scan_live(config: DeskConfig, session: Session, symbols: list[str]) -> list[ScreenerRow]:
    metrics = await get_market_metrics(session, symbols[:20])
    by_sym = {item.symbol: item for item in metrics}
    candidates: list[PutCandidate] = []
    for symbol in symbols[:8]:
        try:
            chains = await fetch_nested_chain(session, symbol)
        except Exception:
            continue
        metric = by_sym.get(symbol)
        earnings = None
        if metric is not None and getattr(metric, "earnings", None) is not None:
            earnings = metric.earnings.expected_report_date
        iv = None if metric is None else metric.tw_implied_volatility_index_rank
        liq = None if metric is None else metric.liquidity_rating
        picked = False
        for chain in chains:
            for exp in chain.expirations:
                if exp.days_to_expiration < 21 or exp.days_to_expiration > 45:
                    continue
                if not exp.strikes:
                    continue
                strike = exp.strikes[len(exp.strikes) // 2]
                candidates.append(
                    PutCandidate(
                        underlying_symbol=symbol,
                        option_symbol=strike.put,
                        dte=exp.days_to_expiration,
                        strike=strike.strike_price,
                        iv_rank=iv,
                        liquidity_rating=liq,
                        earnings_expected_report_date=earnings,
                    )
                )
                picked = True
                break
            if picked:
                break
    return rows_from_puts(candidates, config.risk)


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
