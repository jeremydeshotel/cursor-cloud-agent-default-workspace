from __future__ import annotations

from tastydesk.broker.accounts import (
    fetch_balances,
    fetch_history,
    fetch_positions,
    fetch_trading_status,
    get_account,
)
from tastydesk.broker.instruments import fetch_option_meta
from tastydesk.broker.market_data import fetch_margin_by_underlying, fetch_net_liq
from tastydesk.broker.metrics import fetch_metrics
from tastydesk.broker.session import open_session
from tastydesk.broker.streamer_dxlink import fetch_greeks_and_quotes
from tastydesk.config import DeskConfig
from tastydesk.db.models import GreeksRow, QuoteRow
from tastydesk.db.store import BookStore


async def snapshot_live(config: DeskConfig, store: BookStore) -> int:
    if not config.account_id:
        raise RuntimeError("TASTYDESK_ACCOUNT_ID / config.account_id is required")
    session = open_session(config)
    async with session:
        account = await get_account(session, config.account_id)
        positions = await fetch_positions(session, account)
        balance = await fetch_balances(session, account)
        status = await fetch_trading_status(session, account)
        history = await fetch_history(session, account)
        option_meta = await fetch_option_meta(session, positions)
        metrics = await fetch_metrics(session, positions)
        try:
            greeks, quotes = await fetch_greeks_and_quotes(session, positions, option_meta)
        except Exception:
            greeks, quotes = _empty_greeks_quotes()
        try:
            net_liq = await fetch_net_liq(session, account)
        except Exception:
            net_liq = []
        try:
            margin = await fetch_margin_by_underlying(session, account)
        except Exception:
            margin = []
    return store.replace_book(
        account_number=config.account_id,
        source="live",
        positions=positions,
        balance=balance,
        trading_status=status,
        transactions=history,
        option_meta=option_meta,
        greeks=greeks,
        quotes=quotes,
        metrics=metrics,
        net_liq=net_liq,
        margin_entries=margin,
        roll_gap_days=config.roll_gap_days,
    )


def _empty_greeks_quotes() -> tuple[list[GreeksRow], list[QuoteRow]]:
    return [], []
