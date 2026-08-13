#!/usr/bin/env python3
"""Opt-in live read snapshot into tests/golden/. Never writes secrets. Not a quality gate."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from tastydesk.broker.snapshot import snapshot_live
from tastydesk.config import load_config
from tastydesk.desk.state import default_store


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull a read-only book snapshot (requires OAuth).")
    parser.add_argument(
        "--out",
        default="tests/golden/live_snapshot.json",
        help="Output path relative to tastydesk/ (gitignored unless you anonymize it)",
    )
    args = parser.parse_args()
    config = load_config()
    if not config.has_broker_credentials:
        raise SystemExit("TT_SECRET, TT_REFRESH, and TASTYDESK_ACCOUNT_ID are required")
    store = default_store(config)
    snapshot_id = asyncio.run(snapshot_live(config, store))
    book = store.load_snapshot(snapshot_id)
    payload = {
        "snapshot": book["snapshot"],
        "position_symbols": [p.symbol for p in book["positions"]],
        "campaigns": [
            {
                "id": c.id,
                "underlying": c.underlying_symbol,
                "status": c.status,
                "realized_cash": str(c.realized_cash),
            }
            for c in book["campaigns"]
        ],
    }
    out = Path(args.out)
    if not out.is_absolute():
        out = Path(__file__).resolve().parents[1] / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"wrote {out} snapshot_id={snapshot_id}")


if __name__ == "__main__":
    main()
