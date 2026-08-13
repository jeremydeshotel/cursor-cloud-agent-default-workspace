from __future__ import annotations

from tastydesk.alerts.engine import run_alerts
from tastydesk.analyst.orchestrator import rank_tickets
from tastydesk.analyst.schema import ProposedTicket
from tastydesk.campaign.graph import position_credit_captured
from tastydesk.config import DeskConfig
from tastydesk.db.models import PositionRow
from tastydesk.db.store import BookStore
from tastydesk.gateway.dry_run import dry_run_ticket
from tastydesk.occ import parse_occ
from tastydesk.plugins.base import ManageContext
from tastydesk.plugins.registry import get_plugin
from tastydesk.risk.engine import RiskContext
from tastydesk.screener.scan import scan_watchlist


def risk_context_from_book(config: DeskConfig, book: dict) -> RiskContext:
    return RiskContext(
        account_number=book["snapshot"]["account_number"],
        positions=book["positions"],
        config=config,
        balance=book["balance"],
        trading_status=book["trading_status"],
        option_meta=book["option_meta"],
        greeks=book["greeks"],
        metrics=book["metrics"],
        margin_bp_by_underlying=book["margin_bp_by_underlying"],
        net_liq_peak=book["net_liq_peak"],
    )


def _covering_short_calls(positions: list[PositionRow]) -> set[str]:
    covered: set[str] = set()
    for pos in positions:
        if pos.instrument_type != "Equity Option" or not pos.is_short:
            continue
        parsed = parse_occ(pos.symbol)
        if parsed and parsed.is_call:
            covered.add(pos.underlying_symbol)
    return covered


def _manage_context(
    config: DeskConfig,
    ctx: RiskContext,
    pos: PositionRow,
    book: dict,
) -> ManageContext:
    mapping = book["position_campaigns"]
    camps = {c.id: c for c in book["campaigns"]}
    camp_id = mapping.get(pos.symbol)
    meta = ctx.option_meta.get(pos.symbol)
    return ManageContext(
        account_number=ctx.account_number,
        position=pos,
        campaign=camps.get(camp_id) if camp_id else None,
        meta=meta,
        greeks=ctx.greeks.get(pos.symbol),
        quote=book["quotes"].get(pos.symbol),
        metrics=ctx.metrics.get(pos.underlying_symbol),
        captured=position_credit_captured(pos),
        dte=None if meta is None else meta.days_to_expiration,
        plugin_cfg=config.plugins,
        risk_cfg=config.risk,
    )


def propose_from_book(config: DeskConfig, book: dict) -> list[ProposedTicket]:
    ctx = risk_context_from_book(config, book)
    tickets: list[ProposedTicket] = []
    covered = _covering_short_calls(ctx.positions)
    short_put = get_plugin("short_put")
    wheel = get_plugin("wheel")
    for pos in ctx.positions:
        mctx = _manage_context(config, ctx, pos, book)
        parsed = parse_occ(pos.symbol)
        if pos.instrument_type == "Equity Option" and pos.is_short and parsed and parsed.is_put:
            tickets.extend(short_put.manage(mctx))
        if (
            pos.instrument_type == "Equity"
            and not pos.is_short
            and pos.underlying_symbol not in covered
        ):
            tickets.extend(wheel.manage(mctx))
    return tickets


async def refresh_derived(
    config: DeskConfig,
    store: BookStore,
    *,
    place_order=None,
) -> dict[str, int]:
    snapshot_id = store.latest_snapshot_id(config.account_id or None) or store.latest_snapshot_id()
    if snapshot_id is None:
        return {"alerts": 0, "screener": 0, "tickets": 0}
    book = store.load_snapshot(snapshot_id)
    ctx = risk_context_from_book(config, book)
    alerts = run_alerts(ctx, book["campaigns"], book["position_campaigns"], snapshot_id)
    store.replace_alerts(snapshot_id, alerts)
    screener = await scan_watchlist(config, store)
    tickets = propose_from_book(config, book)
    tickets.extend(get_plugin("short_put").screen_entry(screener, ctx.account_number))
    tickets.extend(get_plugin("credit_spread").screen_entry(screener, ctx.account_number))
    tickets.extend(get_plugin("pmcc").screen_entry(screener, ctx.account_number))
    dry: list[ProposedTicket] = []
    for ticket in tickets:
        dry.append(await dry_run_ticket(ticket, ctx, store, place_order=place_order))
    ranked = rank_tickets(dry, config)
    store.replace_unconfirmed_tickets(ctx.account_number, ranked)
    return {"alerts": len(alerts), "screener": len(screener), "tickets": len(ranked)}
