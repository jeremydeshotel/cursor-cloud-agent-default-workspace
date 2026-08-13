from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tastytrade import Account
from tastytrade.account import AccountBalance, CurrentPosition, TradingStatus, Transaction
from tastytrade.session import Session

from tastydesk.db.models import (
    BalanceRow,
    PositionRow,
    TradingStatusRow,
    TransactionRow,
)


def _model_dict(model: Any) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(mode="json")
    return dict(model)


async def get_account(session: Session, account_number: str) -> Account:
    return await Account.get(session, account_number)


async def fetch_positions(session: Session, account: Account) -> list[PositionRow]:
    raw = await account.get_positions(session, include_marks=True)
    return [_position(item) for item in raw]


async def fetch_balances(session: Session, account: Account) -> BalanceRow:
    raw = await account.get_balances(session)
    return _balance(raw)


async def fetch_trading_status(session: Session, account: Account) -> TradingStatusRow:
    raw = await account.get_trading_status(session)
    return _status(raw)


async def fetch_history(session: Session, account: Account) -> list[TransactionRow]:
    raw = await account.get_history(session, page_offset=None)
    return [_txn(item) for item in raw]


async def order_buying_power_effect(session: Session, account: Account, order: Any) -> Any:
    return await account.get_order_buying_power_effect(session, order)


def _dt(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    return value


def _position(item: CurrentPosition) -> PositionRow:
    return PositionRow(
        account_number=item.account_number,
        symbol=item.symbol,
        instrument_type=str(item.instrument_type.value)
        if hasattr(item.instrument_type, "value")
        else str(item.instrument_type),
        underlying_symbol=item.underlying_symbol,
        quantity=item.quantity,
        quantity_direction=item.quantity_direction,
        average_open_price=item.average_open_price,
        close_price=item.close_price,
        mark=item.mark,
        mark_price=item.mark_price,
        multiplier=item.multiplier,
        cost_effect=item.cost_effect,
        realized_day_gain=item.realized_day_gain,
        realized_today=item.realized_today,
        created_at=_dt(item.created_at),
        updated_at=_dt(item.updated_at),
        expires_at=item.expires_at,
        raw_json=_model_dict(item),
    )


def _balance(item: AccountBalance) -> BalanceRow:
    return BalanceRow(
        account_number=item.account_number,
        cash_balance=item.cash_balance,
        derivative_buying_power=item.derivative_buying_power,
        used_derivative_buying_power=item.used_derivative_buying_power,
        net_liquidating_value=item.net_liquidating_value,
        maintenance_excess=item.maintenance_excess,
        raw_json=_model_dict(item),
    )


def _status(item: TradingStatus) -> TradingStatusRow:
    return TradingStatusRow(
        account_number=item.account_number,
        is_frozen=item.is_frozen,
        is_closing_only=item.is_closing_only,
        is_closed=item.is_closed,
        short_calls_enabled=item.short_calls_enabled,
        options_level=item.options_level,
        raw_json=_model_dict(item),
    )


def _txn(item: Transaction) -> TransactionRow:
    instrument = None
    if item.instrument_type is not None:
        instrument = (
            item.instrument_type.value
            if hasattr(item.instrument_type, "value")
            else str(item.instrument_type)
        )
    action = None
    if item.action is not None:
        action = item.action.value if hasattr(item.action, "value") else str(item.action)
    return TransactionRow(
        id=item.id,
        account_number=item.account_number,
        executed_at=_dt(item.executed_at),
        transaction_type=item.transaction_type,
        transaction_sub_type=item.transaction_sub_type,
        description=item.description,
        net_value=item.net_value,
        symbol=item.symbol,
        instrument_type=instrument,
        underlying_symbol=item.underlying_symbol,
        action=action,
        quantity=item.quantity,
        price=item.price,
        order_id=item.order_id,
        raw_json=_model_dict(item),
    )
