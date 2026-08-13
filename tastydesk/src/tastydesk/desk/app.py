from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from tastydesk.config import DeskConfig, load_config
from tastydesk.desk.routes_positions import positions_page
from tastydesk.desk.routes_risk import risk_page
from tastydesk.desk.state import default_store, load_desk_state
from tastydesk.db.store import BookStore

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"


def create_app(config: DeskConfig | None = None, store: BookStore | None = None) -> FastAPI:
    cfg = config or load_config()
    book = store or default_store(cfg)
    app = FastAPI(title="tastydesk", docs_url=None, redoc_url=None)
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
