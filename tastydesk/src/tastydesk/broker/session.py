from __future__ import annotations

from tastytrade import Session

from tastydesk.config import DeskConfig


def open_session(config: DeskConfig) -> Session:
    if not config.tt_secret or not config.tt_refresh:
        raise RuntimeError("TT_SECRET and TT_REFRESH are required for a live snapshot")
    return Session(
        config.tt_secret,
        config.tt_refresh,
        is_test=config.is_test_session,
    )
