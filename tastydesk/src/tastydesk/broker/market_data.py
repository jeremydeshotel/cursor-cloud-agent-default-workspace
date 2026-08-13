from __future__ import annotations

from decimal import Decimal

from tastytrade.account import Account
from tastytrade.session import Session


async def fetch_margin_by_underlying(
    session: Session, account: Account
) -> list[tuple[str | None, Decimal, Decimal, dict]]:
    report = await account.get_margin_requirements(session)
    rows: list[tuple[str | None, Decimal, Decimal, dict]] = []
    for entry in report.groups:
        if not hasattr(entry, "underlying_symbol"):
            continue
        raw = entry.model_dump(mode="json") if hasattr(entry, "model_dump") else {}
        rows.append(
            (
                entry.underlying_symbol,
                entry.buying_power,
                entry.margin_requirement,
                raw,
            )
        )
    return rows


async def fetch_net_liq(
    session: Session, account: Account
) -> list[tuple[str, Decimal, dict]]:
    history = await account.get_net_liquidating_value_history(session, time_back="1m")
    rows: list[tuple[str, Decimal, dict]] = []
    for item in history:
        raw = item.model_dump(mode="json") if hasattr(item, "model_dump") else {}
        rows.append((item.time, item.total_close, raw))
    return rows
