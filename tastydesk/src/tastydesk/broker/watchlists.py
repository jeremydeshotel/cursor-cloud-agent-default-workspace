from __future__ import annotations

from tastytrade.order import InstrumentType
from tastytrade.session import Session
from tastytrade.watchlists import PrivateWatchlist

from tastydesk.config import DeskConfig


async def pull_private_watchlist(session: Session, name: str) -> list[str]:
    remote = await PrivateWatchlist.get(session, name)
    entries = getattr(remote, "watchlist_entries", None) or []
    symbols: list[str] = []
    for entry in entries:
        if isinstance(entry, dict):
            symbol = entry.get("symbol")
        else:
            symbol = getattr(entry, "symbol", None)
        if symbol:
            symbols.append(str(symbol).upper())
    return symbols


async def push_private_watchlist(session: Session, name: str, symbols: list[str]) -> None:
    remote = PrivateWatchlist(name=name)
    for symbol in symbols:
        remote.add_symbol(symbol, InstrumentType.EQUITY)
    try:
        await remote.update(session)
    except Exception:
        await remote.upload(session)


async def sync_watchlist(config: DeskConfig, session: Session, name: str, local_symbols: list[str]) -> list[str]:
    """Pull broker watchlist when present; otherwise upload the local list."""
    try:
        remote = await pull_private_watchlist(session, name)
        if remote:
            return remote
    except Exception:
        remote = []
    if local_symbols:
        await push_private_watchlist(session, name, local_symbols)
    return local_symbols or remote
