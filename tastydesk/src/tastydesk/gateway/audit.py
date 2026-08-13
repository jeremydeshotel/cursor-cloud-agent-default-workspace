from __future__ import annotations

from typing import Any

from tastydesk.db.store import BookStore


def record_audit(
    store: BookStore,
    *,
    actor: str,
    action: str,
    account_number: str | None,
    request: dict[str, Any],
    response: dict[str, Any],
    dry_run: bool = True,
    broker_order_id: int | None = None,
) -> str:
    if broker_order_id is not None and dry_run:
        raise ValueError("dry-run audit rows must not carry a broker order id")
    return store.write_audit(
        actor=actor,
        action=action,
        account_number=account_number,
        request=request,
        response=response,
        dry_run=dry_run,
        broker_order_id=broker_order_id,
    )
