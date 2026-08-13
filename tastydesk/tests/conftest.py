from __future__ import annotations

from pathlib import Path

import pytest

from tastydesk.config import load_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TASTYDESK_ROOT", str(ROOT))
    monkeypatch.setenv("TASTYDESK_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TASTYDESK_ACCOUNT_ID", "DEMO0001")
    monkeypatch.delenv("TASTYDESK_KILL", raising=False)
    return load_config(ROOT)
