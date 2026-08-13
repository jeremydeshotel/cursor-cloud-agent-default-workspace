from __future__ import annotations

import argparse
import asyncio

import uvicorn

from tastydesk.broker.snapshot import snapshot_live
from tastydesk.config import ensure_env_file, load_config, project_root
from tastydesk.desk.app import create_app
from tastydesk.desk.demo import seed_demo
from tastydesk.desk.refresh import refresh_derived
from tastydesk.desk.state import default_store


def main(argv: list[str] | None = None) -> None:
    ensure_env_file(project_root())
    parser = argparse.ArgumentParser(prog="tastydesk")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("serve", help="Run the local desk (dry-run tickets only)")
    sub.add_parser("seed-demo", help="Load the golden demo book into SQLite")
    sub.add_parser("snapshot", help="Pull a live read-only snapshot (requires OAuth env)")
    sub.add_parser("refresh", help="Rebuild alerts, screener, and dry-run tickets from the latest snapshot")

    args = parser.parse_args(argv)
    config = load_config()
    if args.cmd == "seed-demo":
        store = default_store(config)
        snapshot_id = seed_demo(store, roll_gap_days=config.roll_gap_days)
        counts = asyncio.run(refresh_derived(config, store))
        print(f"demo snapshot_id={snapshot_id} db={config.db_path} derived={counts}")
        return
    if args.cmd == "snapshot":
        store = default_store(config)
        snapshot_id = asyncio.run(snapshot_live(config, store))
        counts = asyncio.run(refresh_derived(config, store))
        print(f"live snapshot_id={snapshot_id} db={config.db_path} derived={counts}")
        return
    if args.cmd == "refresh":
        store = default_store(config)
        counts = asyncio.run(refresh_derived(config, store))
        print(f"derived={counts} db={config.db_path}")
        return
    if args.cmd == "serve":
        store = default_store(config)
        if store.latest_snapshot_id() is None:
            seed_demo(store, roll_gap_days=config.roll_gap_days)
        asyncio.run(refresh_derived(config, store))
        app = create_app(config, store, enable_poll=True)
        uvicorn.run(app, host=config.host, port=config.port, log_level="info")
        return


if __name__ == "__main__":
    main()
