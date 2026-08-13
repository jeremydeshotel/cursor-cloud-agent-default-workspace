from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from tastydesk.desk.state import load_desk_state


def alerts_page(request: Request, templates: Jinja2Templates) -> HTMLResponse:
    state = load_desk_state(request.app.state.config, request.app.state.store)
    alerts = request.app.state.store.list_alerts()
    return templates.TemplateResponse(
        request,
        "alerts.html",
        {"state": state, "active": "alerts", "alerts": alerts},
    )


def ack_alert(request: Request, alert_id: str) -> RedirectResponse:
    request.app.state.store.ack_alert(alert_id)
    return RedirectResponse("/alerts", status_code=303)
