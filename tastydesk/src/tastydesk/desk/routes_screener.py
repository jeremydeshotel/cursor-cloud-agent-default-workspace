from __future__ import annotations

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from tastydesk.desk.state import load_desk_state
from tastydesk.screener.scan import screener_as_dicts


def screener_page(request: Request, templates: Jinja2Templates) -> HTMLResponse:
    state = load_desk_state(request.app.state.config, request.app.state.store)
    store = request.app.state.store
    rows = screener_as_dicts(store.list_screener())
    watchlist = store.list_watchlist_symbols()
    return templates.TemplateResponse(
        request,
        "screener.html",
        {
            "state": state,
            "active": "screener",
            "rows": rows,
            "watchlist": watchlist,
        },
    )
