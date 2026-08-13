from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from tastydesk.desk.state import load_desk_state

router = APIRouter()


def positions_page(request: Request, templates: Jinja2Templates) -> HTMLResponse:
    state = load_desk_state(request.app.state.config, request.app.state.store)
    return templates.TemplateResponse(
        request,
        "positions.html",
        {"state": state, "active": "positions"},
    )
