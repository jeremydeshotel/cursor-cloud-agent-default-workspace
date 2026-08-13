from __future__ import annotations

import asyncio
from decimal import Decimal

from tastytrade import DXLinkStreamer
from tastytrade.dxfeed import Greeks, Quote
from tastytrade.session import Session

from tastydesk.db.models import GreeksRow, OptionMetaRow, PositionRow, QuoteRow


async def fetch_greeks_and_quotes(
    session: Session,
    positions: list[PositionRow],
    option_meta: list[OptionMetaRow],
    *,
    timeout_s: float = 8.0,
) -> tuple[list[GreeksRow], list[QuoteRow]]:
    meta_by_symbol = {item.symbol: item for item in option_meta}
    streamer_to_occ: dict[str, str] = {}
    greeks_symbols: list[str] = []
    quote_symbols: list[str] = []
    for pos in positions:
        if pos.instrument_type == "Equity Option":
            meta = meta_by_symbol.get(pos.symbol)
            streamer = meta.streamer_symbol if meta else pos.symbol
            streamer_to_occ[streamer] = pos.symbol
            greeks_symbols.append(streamer)
            quote_symbols.append(streamer)
        quote_symbols.append(pos.underlying_symbol)

    greeks_symbols = sorted(set(greeks_symbols))
    quote_symbols = sorted(set(quote_symbols))
    if not greeks_symbols and not quote_symbols:
        return [], []

    greeks_out: dict[str, GreeksRow] = {}
    quotes_out: dict[str, QuoteRow] = {}

    async with DXLinkStreamer(session) as streamer:
        if greeks_symbols:
            await streamer.subscribe(Greeks, greeks_symbols)
        if quote_symbols:
            await streamer.subscribe(Quote, quote_symbols)
        deadline = asyncio.get_event_loop().time() + timeout_s
        while asyncio.get_event_loop().time() < deadline:
            pending_g = [s for s in greeks_symbols if streamer_to_occ.get(s, s) not in greeks_out]
            pending_q = [s for s in quote_symbols if s not in quotes_out]
            if not pending_g and not pending_q:
                break
            remaining = max(0.05, deadline - asyncio.get_event_loop().time())
            try:
                greek = await asyncio.wait_for(streamer.get_event(Greeks), timeout=min(0.4, remaining))
            except TimeoutError:
                greek = None
            if greek is not None:
                occ = streamer_to_occ.get(greek.event_symbol, greek.event_symbol)
                greeks_out[occ] = GreeksRow(
                    symbol=occ,
                    streamer_symbol=greek.event_symbol,
                    delta=Decimal(str(greek.delta)),
                    gamma=Decimal(str(greek.gamma)),
                    theta=Decimal(str(greek.theta)),
                    vega=Decimal(str(greek.vega)),
                    rho=Decimal(str(greek.rho)),
                    volatility=Decimal(str(greek.volatility)),
                    price=Decimal(str(greek.price)),
                )
            try:
                quote = await asyncio.wait_for(streamer.get_event(Quote), timeout=min(0.4, remaining))
            except TimeoutError:
                quote = None
            if quote is not None:
                occ = streamer_to_occ.get(quote.event_symbol, quote.event_symbol)
                mid = None
                if quote.bid_price is not None and quote.ask_price is not None:
                    mid = (Decimal(str(quote.bid_price)) + Decimal(str(quote.ask_price))) / 2
                quotes_out[occ] = QuoteRow(
                    symbol=occ,
                    bid=None if quote.bid_price is None else Decimal(str(quote.bid_price)),
                    ask=None if quote.ask_price is None else Decimal(str(quote.ask_price)),
                    mark=mid,
                )

    return list(greeks_out.values()), list(quotes_out.values())
