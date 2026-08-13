from __future__ import annotations

from decimal import Decimal

from tastydesk.campaign.pnl import campaign_mark_pnl, credit_captured_pct
from tastydesk.db.models import CampaignRow, GreeksRow, PositionRow


def net_delta(positions: list[PositionRow], greeks: dict[str, GreeksRow]) -> Decimal:
    total = Decimal("0")
    for pos in positions:
        if pos.instrument_type == "Equity":
            total += pos.signed_quantity
            continue
        greek = greeks.get(pos.symbol)
        if greek is None or greek.delta is None:
            continue
        total += greek.delta * pos.multiplier * pos.signed_quantity
    return total


def position_credit_captured(pos: PositionRow) -> Decimal | None:
    return credit_captured_pct(
        cost_effect=pos.cost_effect,
        average_open_price=pos.average_open_price,
        mark=pos.display_mark,
    )


def position_mark_pnl(pos: PositionRow) -> Decimal:
    return campaign_mark_pnl(
        cost_effect=pos.cost_effect,
        average_open_price=pos.average_open_price,
        mark=pos.display_mark,
        multiplier=pos.multiplier,
        signed_quantity=pos.signed_quantity,
    )


def attach_positions(
    campaigns: list[CampaignRow],
    positions: list[PositionRow],
) -> dict[str, str]:
    """Map position symbol → campaign id (open/assigned, same underlying)."""
    mapping: dict[str, str] = {}
    by_und: dict[str, list[CampaignRow]] = {}
    for camp in campaigns:
        if camp.status == "closed":
            continue
        by_und.setdefault(camp.underlying_symbol, []).append(camp)
    for pos in positions:
        camps = by_und.get(pos.underlying_symbol) or []
        if not camps:
            continue
        mapping[pos.symbol] = camps[-1].id
    return mapping
