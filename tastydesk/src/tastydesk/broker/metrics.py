from __future__ import annotations

from tastytrade.metrics import get_market_metrics
from tastytrade.session import Session

from tastydesk.db.models import MetricsRow, PositionRow


async def fetch_metrics(session: Session, positions: list[PositionRow]) -> list[MetricsRow]:
    symbols = sorted({pos.underlying_symbol for pos in positions})
    if not symbols:
        return []
    raw = await get_market_metrics(session, symbols)
    rows: list[MetricsRow] = []
    for item in raw:
        earnings_date = None
        if item.earnings is not None:
            earnings_date = item.earnings.expected_report_date
        rows.append(
            MetricsRow(
                symbol=item.symbol,
                tw_implied_volatility_index_rank=item.tw_implied_volatility_index_rank,
                implied_volatility_percentile=item.implied_volatility_percentile,
                liquidity_rating=item.liquidity_rating,
                beta=item.beta,
                earnings_expected_report_date=earnings_date,
                dividend_ex_date=item.dividend_ex_date,
                raw_json=item.model_dump(mode="json") if hasattr(item, "model_dump") else {},
            )
        )
    return rows
