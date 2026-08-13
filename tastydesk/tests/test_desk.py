from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from tastydesk.desk.app import create_app
from tastydesk.desk.demo import seed_demo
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
    config.account_id = "DEMO0001"
    client = TestClient(create_app(config, store))

    positions = client.get("/")
    assert positions.status_code == 200
    body = positions.text.lower()
    assert "aapl" in body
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


def test_phase1_src_does_not_call_place_order():
    src = Path(__file__).resolve().parents[1] / "src"
    hits: list[str] = []
    for path in src.rglob("*.py"):
        content = path.read_text(encoding="utf-8")
        if "place_order" in content or "place_complex_order" in content:
            hits.append(str(path))
    assert hits == []
