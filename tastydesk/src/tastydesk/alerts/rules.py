from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from tastydesk.campaign.graph import position_credit_captured
from tastydesk.db.models import AlertKind, AlertRow, CampaignRow, PositionRow, Severity
from tastydesk.occ import parse_occ
from tastydesk.risk.engine import RiskContext


def _cfg(risk: dict, *keys: str, default: object) -> object:
    cur: object = risk
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _alert(
    *,
    snapshot_id: int | None,
    account: str,
    kind: AlertKind,
    severity: Severity,
    message: str,
    symbol: str | None,
    underlying: str | None,
    campaign_id: str | None,
    inputs: dict,
) -> AlertRow:
    key = f"{snapshot_id}:{kind}:{symbol or underlying or account}"
    return AlertRow(
        id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"tastydesk-alert:{key}")),
        snapshot_id=snapshot_id,
        account_number=account,
        kind=kind,
        severity=severity,
        message=message,
        symbol=symbol,
        underlying_symbol=underlying,
        campaign_id=campaign_id,
        inputs=inputs,
        acked=False,
        created_at=datetime.now(timezone.utc),
    )


def evaluate_position_alerts(
    ctx: RiskContext,
    campaigns: list[CampaignRow],
    position_campaigns: dict[str, str],
    snapshot_id: int | None,
) -> list[AlertRow]:
    """Map open book state to warn/hard alerts. Never constructs or sends orders."""
    risk = ctx.config.risk
    dte_warn = int(_cfg(risk, "manage", "dte_warn", default=21))
    dte_hard = int(_cfg(risk, "manage", "dte_hard", default=7))
    delta_warn = Decimal(str(_cfg(risk, "manage", "delta_warn", default="0.25")))
    delta_challenge = Decimal(str(_cfg(risk, "manage", "delta_challenge", default="0.40")))
    close_warn = Decimal(str(_cfg(risk, "manage", "close_warn", default="0.50")))
    camp_by_id = {c.id: c for c in campaigns}
    out: list[AlertRow] = []
    seen: set[tuple[str, str]] = set()

    def add(alert: AlertRow) -> None:
        key = (alert.kind, alert.symbol or alert.underlying_symbol or "")
        if key in seen:
            return
        seen.add(key)
        out.append(alert)

    for pos in ctx.positions:
        camp_id = position_campaigns.get(pos.symbol)
        camp = camp_by_id.get(camp_id) if camp_id else None
        if pos.instrument_type == "Equity Option" and pos.is_short:
            _short_option_alerts(
                ctx,
                pos,
                camp,
                snapshot_id,
                dte_warn,
                dte_hard,
                delta_warn,
                delta_challenge,
                close_warn,
                add,
            )
        if camp is not None and camp.status == "assigned" and pos.instrument_type == "Equity":
            add(
                _alert(
                    snapshot_id=snapshot_id,
                    account=ctx.account_number,
                    kind="assignment",
                    severity="warn",
                    message=(
                        f"{pos.underlying_symbol} shares from assignment are on the book. "
                        "Overnight gap risk is not prevented by an alert."
                    ),
                    symbol=pos.symbol,
                    underlying=pos.underlying_symbol,
                    campaign_id=camp.id,
                    inputs={"shares_qty": str(camp.shares_qty)},
                )
            )
    return out


def _short_option_alerts(
    ctx: RiskContext,
    pos: PositionRow,
    camp: CampaignRow | None,
    snapshot_id: int | None,
    dte_warn: int,
    dte_hard: int,
    delta_warn: Decimal,
    delta_challenge: Decimal,
    close_warn: Decimal,
    add,
) -> None:
    meta = ctx.option_meta.get(pos.symbol)
    parsed = parse_occ(pos.symbol)
    dte = meta.days_to_expiration if meta else None
    if dte is None and parsed is not None:
        dte = (parsed.expiration - date.today()).days
    greek = ctx.greeks.get(pos.symbol)
    abs_delta = abs(greek.delta) if greek and greek.delta is not None else None
    captured = position_credit_captured(pos)
    account = ctx.account_number
    camp_id = None if camp is None else camp.id

    if dte is not None and dte <= dte_hard:
        add(
            _alert(
                snapshot_id=snapshot_id,
                account=account,
                kind="dte",
                severity="hard_block",
                message=f"{pos.symbol} DTE {dte} is at or below the hard management floor.",
                symbol=pos.symbol,
                underlying=pos.underlying_symbol,
                campaign_id=camp_id,
                inputs={"dte": dte, "threshold": dte_hard},
            )
        )
    elif dte is not None and dte <= dte_warn:
        add(
            _alert(
                snapshot_id=snapshot_id,
                account=account,
                kind="dte",
                severity="warn",
                message=f"{pos.symbol} DTE {dte} is inside the management warning window.",
                symbol=pos.symbol,
                underlying=pos.underlying_symbol,
                campaign_id=camp_id,
                inputs={"dte": dte, "threshold": dte_warn},
            )
        )

    if abs_delta is not None and abs_delta >= delta_warn:
        challenged = abs_delta >= delta_challenge
        add(
            _alert(
                snapshot_id=snapshot_id,
                account=account,
                kind="delta",
                severity="warn",
                message=(
                    f"{pos.symbol} short |delta| {abs_delta} is in the challenged zone."
                    if challenged
                    else f"{pos.symbol} short |delta| {abs_delta} is above the management warning."
                ),
                symbol=pos.symbol,
                underlying=pos.underlying_symbol,
                campaign_id=camp_id,
                inputs={"abs_delta": str(abs_delta), "threshold": str(delta_challenge if challenged else delta_warn)},
            )
        )

    if captured is not None and captured >= close_warn:
        add(
            _alert(
                snapshot_id=snapshot_id,
                account=account,
                kind="credit_captured",
                severity="warn",
                message=f"{pos.symbol} premium captured is at or above the close warning.",
                symbol=pos.symbol,
                underlying=pos.underlying_symbol,
                campaign_id=camp_id,
                inputs={"credit_captured_pct": str(captured)},
            )
        )
        add(
            _alert(
                snapshot_id=snapshot_id,
                account=account,
                kind="close",
                severity="warn",
                message=f"{pos.symbol} is a close candidate (captured premium warning). No order is sent.",
                symbol=pos.symbol,
                underlying=pos.underlying_symbol,
                campaign_id=camp_id,
                inputs={"credit_captured_pct": str(captured)},
            )
        )

    challenged_put = False
    if parsed is not None and parsed.is_put:
        if abs_delta is not None and abs_delta >= delta_challenge:
            challenged_put = True
        if dte is not None and dte <= dte_warn:
            challenged_put = True
    if challenged_put:
        add(
            _alert(
                snapshot_id=snapshot_id,
                account=account,
                kind="roll",
                severity="warn",
                message=(
                    f"{pos.symbol} is challenged (|delta| ≥ {delta_challenge} or DTE ≤ {dte_warn}). "
                    "A roll may be proposed; no order is sent."
                ),
                symbol=pos.symbol,
                underlying=pos.underlying_symbol,
                campaign_id=camp_id,
                inputs={
                    "dte": dte,
                    "abs_delta": None if abs_delta is None else str(abs_delta),
                },
            )
        )
