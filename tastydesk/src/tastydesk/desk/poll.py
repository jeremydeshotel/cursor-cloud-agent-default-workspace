from __future__ import annotations

import asyncio
import logging

from tastydesk.broker.snapshot import snapshot_live
from tastydesk.config import DeskConfig
from tastydesk.db.store import BookStore
from tastydesk.desk.refresh import refresh_derived

logger = logging.getLogger(__name__)


async def poll_book(config: DeskConfig, store: BookStore) -> None:
    """Recompute alerts/screener/tickets on an interval. Optional live snapshot if OAuth is set."""
    while True:
        await asyncio.sleep(max(5, int(config.poll_seconds)))
        try:
            if config.has_broker_credentials:
                await snapshot_live(config, store)
            await refresh_derived(config, store)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("poll cycle failed; live sends stay off")
