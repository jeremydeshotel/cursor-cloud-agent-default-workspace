from __future__ import annotations

import asyncio
from tastydesk.desk.demo import seed_demo
from tastydesk.desk.refresh import propose_from_book, risk_context_from_book
from tastydesk.desk.state import default_store
from tastydesk.gateway.dry_run import dry_run_ticket


class _Unplaced:
    def model_dump(self, mode: str = "json") -> dict:
        return {"status": "Received", "legs": [], "id": None}


class _Response:
    order = _Unplaced()
    buying_power_effect = {"change_in_buying_power": "-1100"}
    warnings: list[str] = []
    errors: list[str] = []
    fee_calculation = {"total_fees": "1.32"}


async def _fake_place_order(session, order, *, dry_run: bool):
    assert dry_run is True
    assert getattr(order, "id", None) is None or (isinstance(order, dict) and order.get("id") is None)
    return _Response()


def test_dry_run_persists_unplaced_order_without_id(config):
    store = default_store(config)
    seed_demo(store, roll_gap_days=config.roll_gap_days)
    book = store.load_snapshot(store.latest_snapshot_id())
    ctx = risk_context_from_book(config, book)
    tickets = propose_from_book(config, book)
    rolls = [t for t in tickets if t.intent == "roll"]
    assert rolls
    ticket = asyncio.run(dry_run_ticket(rolls[0], ctx, store, place_order=_fake_place_order))
    assert ticket.dry_run.status == "ok"
    assert ticket.dry_run.broker_order_id is None
    assert ticket.dry_run.unplaced_order is not None
    assert ticket.dry_run.unplaced_order.get("id") is None
    assert not hasattr(ticket.dry_run.unplaced_order, "id") or ticket.dry_run.unplaced_order.get("id") is None
    audit = store.list_audit()
    assert audit
    assert all(row["broker_order_id"] is None for row in audit)
    assert all(row["dry_run"] is True for row in audit)
    payload = ticket.to_json()
    store.upsert_ticket(ticket)
    stored = store.get_ticket(payload["ticket_id"])
    assert stored is not None
    assert stored["dry_run"]["broker_order_id"] is None
    confirmed = store.confirm_ticket(payload["ticket_id"])
    assert confirmed is not None
    assert confirmed["confirmed_at"]
    assert confirmed["dry_run"]["broker_order_id"] is None
