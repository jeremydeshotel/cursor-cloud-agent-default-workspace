from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from tastydesk.db.models import (
    CampaignEventRow,
    CampaignRow,
    EventType,
    StrategyPlugin,
    TransactionRow,
)
from tastydesk.occ import parse_occ, within_days

EQUITY = "Equity"
EQUITY_OPTION = "Equity Option"
STO = "Sell to Open"
BTC = "Buy to Close"
BTO = "Buy to Open"


def _underlying(txn: TransactionRow, parsed_root: str | None) -> str | None:
    if txn.underlying_symbol:
        return txn.underlying_symbol
    if parsed_root:
        return parsed_root
    if txn.instrument_type == EQUITY and txn.symbol:
        return txn.symbol
    return None


def _is_assignment(txn: TransactionRow) -> bool:
    blob = f"{txn.transaction_type} {txn.transaction_sub_type} {txn.description}".lower()
    return "assign" in blob or "receive deliver" in blob or "receive-deliver" in blob


@dataclass
class _LiveCampaign:
    row: CampaignRow
    short_put_qty: Decimal = Decimal("0")
    short_call_qty: Decimal = Decimal("0")
    last_put_btc_at: datetime | None = None
    last_put_btc_event: CampaignEventRow | None = None


def reconstruct_campaigns(
    transactions: list[TransactionRow],
    *,
    roll_gap_days: int = 3,
) -> list[CampaignRow]:
    """Walk fills chronologically and build campaign graphs (no broker order chains)."""
    ordered = sorted(transactions, key=lambda t: (t.executed_at, t.id))
    live: dict[str, list[_LiveCampaign]] = {}
    closed: list[CampaignRow] = []

    for txn in ordered:
        parsed = parse_occ(txn.symbol) if txn.symbol else None
        underlying = _underlying(txn, parsed.root if parsed else None)
        if not underlying:
            continue
        books = live.setdefault(underlying, [])

        if txn.instrument_type == EQUITY_OPTION and parsed and parsed.is_put:
            _handle_put(txn, underlying, books, roll_gap_days)
        elif txn.instrument_type == EQUITY_OPTION and parsed and parsed.is_call:
            _handle_call(txn, underlying, books)
        elif txn.instrument_type == EQUITY or _is_assignment(txn):
            _handle_equity(txn, underlying, books)
        elif txn.transaction_type.lower() == "money movement" and "dividend" in (
            txn.transaction_sub_type or ""
        ).lower():
            camp = _active(books)
            if camp:
                _add_event(camp, txn, "dividend")

        _close_finished(books, closed)

    remaining: list[CampaignRow] = []
    for books in live.values():
        for camp in books:
            _close_unrolled_btc(camp)
            _finalize_pnl(camp.row)
            remaining.append(camp.row)
    remaining.extend(closed)
    remaining.sort(key=lambda c: c.opened_at)
    return remaining


def _active(books: list[_LiveCampaign]) -> _LiveCampaign | None:
    open_ones = [c for c in books if c.row.status != "closed"]
    return open_ones[-1] if open_ones else None


def _handle_put(
    txn: TransactionRow,
    underlying: str,
    books: list[_LiveCampaign],
    roll_gap_days: int,
) -> None:
    action = txn.action or ""
    qty = abs(txn.quantity or Decimal("0"))
    camp = _active(books)

    if action == STO:
        if (
            camp
            and camp.last_put_btc_at is not None
            and within_days(txn.executed_at, camp.last_put_btc_at, roll_gap_days)
        ):
            if camp.last_put_btc_event is not None:
                camp.last_put_btc_event.event_type = "roll"
            _add_event(camp, txn, "roll")
            camp.short_put_qty += qty
            camp.last_put_btc_at = None
            camp.last_put_btc_event = None
            return
        if camp and camp.short_put_qty > 0 and camp.row.status == "open":
            _add_event(camp, txn, "open")
            camp.short_put_qty += qty
            return
        new = _new_campaign(txn, underlying, "short_put")
        _add_event(new, txn, "open")
        new.short_put_qty = qty
        new.row.opening_credit = txn.net_value
        books.append(new)
        return

    if action == BTC and camp:
        _add_event(camp, txn, "close")
        camp.short_put_qty = max(Decimal("0"), camp.short_put_qty - qty)
        camp.last_put_btc_at = txn.executed_at
        camp.last_put_btc_event = camp.row.events[-1]


def _handle_call(
    txn: TransactionRow,
    underlying: str,
    books: list[_LiveCampaign],
) -> None:
    action = txn.action or ""
    qty = abs(txn.quantity or Decimal("0"))
    camp = _active(books)
    if camp is None:
        if action == BTO:
            new = _new_campaign(txn, underlying, "pmcc")
            _add_event(new, txn, "open")
            books.append(new)
        return

    if action == STO and camp.row.shares_qty > 0:
        _add_event(camp, txn, "cc_open")
        camp.short_call_qty += qty
        if camp.row.strategy_plugin == "short_put":
            camp.row.strategy_plugin = "wheel"
        return
    if action == BTC and camp.short_call_qty > 0:
        _add_event(camp, txn, "cc_close")
        camp.short_call_qty = max(Decimal("0"), camp.short_call_qty - qty)
        return
    if action == BTO and camp.row.strategy_plugin in {"pmcc", "credit_spread"}:
        _add_event(camp, txn, "open")
        return
    if action == STO and camp.row.strategy_plugin == "pmcc":
        _add_event(camp, txn, "open")
        camp.short_call_qty += qty


def _handle_equity(
    txn: TransactionRow,
    underlying: str,
    books: list[_LiveCampaign],
) -> None:
    camp = _active(books)
    qty = abs(txn.quantity or Decimal("0"))
    action = (txn.action or "").lower()
    assigned = _is_assignment(txn)

    if camp is None:
        return

    incoming_shares = assigned or (
        txn.instrument_type == EQUITY and ("buy" in action or action == "") and qty >= 100
    )
    if incoming_shares and camp.short_put_qty >= 0:
        _add_event(camp, txn, "assignment")
        camp.row.status = "assigned"
        camp.row.strategy_plugin = "wheel"
        camp.row.shares_qty += qty if qty else Decimal("100") * max(camp.short_put_qty, Decimal("1"))
        if txn.price is not None:
            camp.row.share_avg_price = txn.price
        camp.short_put_qty = Decimal("0")
        return

    if txn.instrument_type == EQUITY and "sell" in action:
        camp.row.shares_qty = max(Decimal("0"), camp.row.shares_qty - qty)
        _add_event(camp, txn, "close")


def _close_finished(books: list[_LiveCampaign], closed: list[CampaignRow]) -> None:
    still: list[_LiveCampaign] = []
    for camp in books:
        # Do not close on BTC — a roll STO may still arrive within roll_gap_days.
        if (
            camp.short_put_qty == 0
            and camp.short_call_qty == 0
            and camp.row.shares_qty == 0
            and camp.row.status == "assigned"
        ):
            camp.row.status = "closed"
            camp.row.closed_at = camp.row.events[-1].executed_at
            _finalize_pnl(camp.row)
            closed.append(camp.row)
            continue
        still.append(camp)
    books[:] = still


def _close_unrolled_btc(camp: _LiveCampaign) -> None:
    """After history ends, a BTC with no replacement STO is a close, not an open roll."""
    if (
        camp.short_put_qty == 0
        and camp.short_call_qty == 0
        and camp.row.shares_qty == 0
        and camp.row.status == "open"
        and camp.last_put_btc_at is not None
    ):
        camp.row.status = "closed"
        camp.row.closed_at = camp.last_put_btc_at


def _new_campaign(
    txn: TransactionRow,
    underlying: str,
    plugin: StrategyPlugin,
) -> _LiveCampaign:
    row = CampaignRow(
        id=f"campaign-{txn.id}",
        account_number=txn.account_number,
        underlying_symbol=underlying,
        strategy_plugin=plugin,
        status="open",
        opened_at=txn.executed_at,
        realized_cash=Decimal("0"),
        opening_credit=Decimal("0"),
        shares_qty=Decimal("0"),
    )
    return _LiveCampaign(row=row)


def _add_event(
    camp: _LiveCampaign,
    txn: TransactionRow,
    event_type: EventType,
) -> None:
    camp.row.events.append(
        CampaignEventRow(
            campaign_id=camp.row.id,
            event_type=event_type,
            transaction_id=txn.id,
            order_id=txn.order_id,
            symbol=txn.symbol,
            action=txn.action,
            quantity=txn.quantity,
            price=txn.price,
            net_value=txn.net_value,
            executed_at=txn.executed_at,
        )
    )


def _finalize_pnl(row: CampaignRow) -> None:
    row.realized_cash = sum((e.net_value for e in row.events), Decimal("0"))
    if row.shares_qty <= 0:
        row.effective_basis = None
        return
    premium = sum(
        (e.net_value for e in row.events if e.event_type != "assignment"),
        Decimal("0"),
    )
    share_cost = (row.share_avg_price or Decimal("0")) * row.shares_qty
    row.effective_basis = (share_cost - premium) / row.shares_qty


def campaign_mark_pnl(
    *,
    cost_effect: str,
    average_open_price: Decimal,
    mark: Decimal,
    multiplier: Decimal,
    signed_quantity: Decimal,
) -> Decimal:
    """Open mark P/L for a single position. Not a return target."""
    direction = Decimal("-1") if cost_effect.lower() == "credit" else Decimal("1")
    return (mark - average_open_price) * multiplier * abs(signed_quantity) * direction


def credit_captured_pct(
    *,
    cost_effect: str,
    average_open_price: Decimal,
    mark: Decimal,
) -> Decimal | None:
    if cost_effect.lower() != "credit" or average_open_price == 0:
        return None
    return (average_open_price - mark) / average_open_price
