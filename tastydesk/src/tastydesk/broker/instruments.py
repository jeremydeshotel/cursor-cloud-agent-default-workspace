from __future__ import annotations

from datetime import date

from tastytrade.instruments import NestedOptionChain, Option
from tastytrade.session import Session

from tastydesk.db.models import OptionMetaRow, PositionRow
from tastydesk.occ import parse_occ


async def fetch_option_meta(
    session: Session, positions: list[PositionRow]
) -> list[OptionMetaRow]:
    rows: list[OptionMetaRow] = []
    seen: set[str] = set()
    for pos in positions:
        if pos.instrument_type != "Equity Option" or pos.symbol in seen:
            continue
        seen.add(pos.symbol)
        try:
            option = await Option.get(session, pos.symbol)
        except Exception:
            parsed = parse_occ(pos.symbol)
            if parsed is None:
                continue
            dte = (parsed.expiration - date.today()).days
            rows.append(
                OptionMetaRow(
                    symbol=pos.symbol,
                    strike_price=parsed.strike,
                    expiration_date=parsed.expiration,
                    days_to_expiration=dte,
                    option_type=parsed.option_type,
                    settlement_type="Physical",
                    exercise_style="American",
                    streamer_symbol=Option.occ_to_streamer_symbol(pos.symbol)
                    if len(pos.symbol.replace(" ", "")) >= 15
                    else f".{parsed.root}{parsed.expiration.strftime('%y%m%d')}{parsed.option_type}{parsed.strike:g}",
                    shares_per_contract=100,
                )
            )
            continue
        rows.append(
            OptionMetaRow(
                symbol=option.symbol,
                strike_price=option.strike_price,
                expiration_date=option.expiration_date,
                days_to_expiration=option.days_to_expiration,
                option_type=str(option.option_type.value)
                if hasattr(option.option_type, "value")
                else str(option.option_type),
                settlement_type=option.settlement_type,
                exercise_style=option.exercise_style,
                streamer_symbol=option.streamer_symbol,
                shares_per_contract=option.shares_per_contract,
            )
        )
    return rows


async def fetch_nested_chain(session: Session, symbol: str) -> list[NestedOptionChain]:
    return await NestedOptionChain.get(session, symbol)
