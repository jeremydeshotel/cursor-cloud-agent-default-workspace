from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from tastydesk.config import DeskConfig, load_config
from tastydesk.desk.poll import poll_book
from tastydesk.desk.routes_alerts import ack_alert, alerts_page
from tastydesk.desk.routes_positions import positions_page
from tastydesk.desk.routes_risk import risk_page
from tastydesk.desk.routes_screener import screener_page
from tastydesk.desk.routes_tickets import confirm_ticket, ticket_page, tickets_page
from tastydesk.desk.state import default_store, load_desk_state
from tastydesk.db.store import BookStore

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"


def create_app(
    config: DeskConfig | None = None,
    store: BookStore | None = None,
    *,
    enable_poll: bool = False,
) -> FastAPI:
    cfg = config or load_config()
    book = store or default_store(cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        task: asyncio.Task[None] | None = None
        if enable_poll:
            task = asyncio.create_task(poll_book(cfg, book))
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(title="tastydesk", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.config = cfg
    app.state.store = book
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.state.templates = templates
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def positions(request: Request) -> HTMLResponse:
        return positions_page(request, templates)

    @app.get("/risk", response_class=HTMLResponse)
    async def risk(request: Request) -> HTMLResponse:
        return risk_page(request, templates)

    @app.get("/alerts", response_class=HTMLResponse)
    async def alerts(request: Request) -> HTMLResponse:
        return alerts_page(request, templates)

    @app.post("/alerts/{alert_id}/ack")
    async def alerts_ack(request: Request, alert_id: str) -> RedirectResponse:
        return ack_alert(request, alert_id)

    @app.get("/screener", response_class=HTMLResponse)
    async def screener(request: Request) -> HTMLResponse:
        return screener_page(request, templates)

    @app.get("/tickets", response_class=HTMLResponse)
    async def tickets(request: Request) -> HTMLResponse:
        return tickets_page(request, templates)

    @app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
    async def ticket(request: Request, ticket_id: str) -> HTMLResponse:
        return ticket_page(request, templates, ticket_id)

    @app.post("/tickets/{ticket_id}/confirm")
    async def ticket_confirm(request: Request, ticket_id: str) -> RedirectResponse:
        return confirm_ticket(request, ticket_id)

    @app.get("/health")
    async def health(request: Request) -> dict[str, object]:
        state = load_desk_state(request.app.state.config, request.app.state.store)
        return {
            "ok": True,
            "account": state.account_number,
            "live_sends": False,
            "kill_switch": state.kill_switch,
            "snapshot_id": state.snapshot_id,
        }

    return app
