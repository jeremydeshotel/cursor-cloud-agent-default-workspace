from __future__ import annotations

from tastydesk.alerts.rules import evaluate_position_alerts
from tastydesk.db.models import AlertRow, CampaignRow
from tastydesk.risk.engine import RiskContext


def run_alerts(
    ctx: RiskContext,
    campaigns: list[CampaignRow],
    position_campaigns: dict[str, str],
    snapshot_id: int | None,
) -> list[AlertRow]:
    return evaluate_position_alerts(ctx, campaigns, position_campaigns, snapshot_id)
