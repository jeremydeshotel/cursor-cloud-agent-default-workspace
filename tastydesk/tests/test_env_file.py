from __future__ import annotations

from tastydesk.config import DEFAULT_ENV, ensure_env_file


def test_ensure_env_file_creates_from_example(tmp_path):
    example = tmp_path / ".env.example"
    example.write_text("TASTYDESK_DEMO=1\nTASTYDESK_ACCOUNT_ID=DEMO0001\n", encoding="utf-8")
    path = ensure_env_file(tmp_path)
    assert path == tmp_path / ".env"
    text = path.read_text(encoding="utf-8")
    assert "TASTYDESK_DEMO=1" in text
    assert "TASTYDESK_ACCOUNT_ID=DEMO0001" in text
    path.write_text("KEEP=1\n", encoding="utf-8")
    ensure_env_file(tmp_path)
    assert path.read_text(encoding="utf-8") == "KEEP=1\n"


def test_ensure_env_file_defaults_when_example_missing(tmp_path):
    path = ensure_env_file(tmp_path)
    assert path.exists()
    assert "TASTYDESK_ACCOUNT_ID=DEMO0001" in path.read_text(encoding="utf-8")
    assert "TT_SECRET" in DEFAULT_ENV
