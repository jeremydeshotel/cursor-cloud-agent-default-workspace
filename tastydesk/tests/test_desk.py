from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from tastydesk.desk.app import create_app
from tastydesk.desk.demo import seed_demo
from tastydesk.desk.refresh import refresh_derived
from tastydesk.desk.state import default_store

FORBIDDEN = (
    "guaranteed",
    "monthly return",
    "set and forget",
    "target %",
)


def test_desk_pages_and_copy(config):
    store = default_store(config)
    seed_demo(store, roll_gap_days=config.roll_gap_days)
    asyncio.run(refresh_derived(config, store))
    config.account_id = "DEMO0001"
    client = TestClient(create_app(config, store))

    positions = client.get("/")
    assert positions.status_code == 200
    body = positions.text.lower()
    assert "aapl" in body
    assert "qqq" in body
    assert "campaign" in body
    assert "live sends off" in body
    assert "nvda" in body
    for phrase in FORBIDDEN:
        assert phrase not in body

    risk = client.get("/risk")
    assert risk.status_code == 200
    risk_body = risk.text.lower()
    assert "max_contracts_underlying" in risk_body
    assert "hard_block" in risk_body or "hard block" in risk_body
    for phrase in FORBIDDEN:
        assert phrase not in risk_body

    alerts = client.get("/alerts")
    assert alerts.status_code == 200
    assert "roll" in alerts.text.lower()
    assert "challenged" in alerts.text.lower() or "delta" in alerts.text.lower()

    screener = client.get("/screener")
    assert screener.status_code == 200
    assert "local_estimate" in screener.text.lower()
    assert "iv rank" in screener.text.lower()

    tickets = client.get("/tickets")
    assert tickets.status_code == 200
    assert "send stays off" in tickets.text.lower() or "send" in tickets.text.lower()

    health = client.get("/health")
    assert health.json()["live_sends"] is False


def test_templates_have_no_yield_promises():
    root = Path(__file__).resolve().parents[1] / "src" / "tastydesk" / "desk"
    text = ""
    for path in root.rglob("*"):
        if path.suffix in {".html", ".css", ".py"}:
            text += path.read_text(encoding="utf-8").lower() + "\n"
    for phrase in FORBIDDEN:
        assert phrase not in text


def test_place_order_only_in_gateway_with_dry_run_true():
    src = Path(__file__).resolve().parents[1] / "src"
    sdk_hits: list[Path] = []
    for path in src.rglob("*.py"):
        content = path.read_text(encoding="utf-8")
        assert "dry_run=False" not in content
        assert "dry_run = False" not in content
        if "account.place_order" in content or "place_complex_order" in content:
            sdk_hits.append(path)
    assert sdk_hits
    for path in sdk_hits:
        rel = path.relative_to(src).as_posix()
        assert rel == "tastydesk/gateway/dry_run.py"
        assert "dry_run=True" in path.read_text(encoding="utf-8")
