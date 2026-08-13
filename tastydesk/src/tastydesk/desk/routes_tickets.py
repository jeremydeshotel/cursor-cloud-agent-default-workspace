from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from tastydesk.desk.state import load_desk_state


def tickets_page(request: Request, templates: Jinja2Templates) -> HTMLResponse:
    state = load_desk_state(request.app.state.config, request.app.state.store)
    tickets = request.app.state.store.list_tickets(state.account_number)
    return templates.TemplateResponse(
        request,
        "tickets.html",
        {"state": state, "active": "tickets", "tickets": tickets},
    )


def ticket_page(request: Request, templates: Jinja2Templates, ticket_id: str) -> HTMLResponse:
    state = load_desk_state(request.app.state.config, request.app.state.store)
    ticket = request.app.state.store.get_ticket(ticket_id)
    return templates.TemplateResponse(
        request,
        "ticket.html",
        {"state": state, "active": "tickets", "ticket": ticket},
    )


def confirm_ticket(request: Request, ticket_id: str) -> RedirectResponse:
    request.app.state.store.confirm_ticket(ticket_id)
    request.app.state.store.write_audit(
        actor="human",
        action="confirm_intent",
        account_number=request.app.state.config.account_id,
        request={"ticket_id": ticket_id},
        response={"persisted": True, "live_send": False},
        dry_run=True,
        broker_order_id=None,
    )
    return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)
