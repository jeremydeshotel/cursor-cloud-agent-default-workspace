from __future__ import annotations

from tastydesk.analyst.orchestrator import deterministic_rank
from tastydesk.analyst.schema import DryRunBlock, ProposedLeg, ProposedTicket, RiskBlock, utcnow
from tastydesk.db.models import Finding


def _ticket(intent: str, hard: bool) -> ProposedTicket:
    findings = []
    if hard:
        findings.append(
            Finding(
                rule_id="gateway_live_disabled",
                severity="hard_block",
                message="Live sends are off.",
                inputs={},
                threshold=False,
                actual=False,
            )
        )
    return ProposedTicket(
        ticket_id=f"t-{intent}-{hard}",
        account_number="DEMO0001",
        strategy_plugin="short_put",
        intent=intent,  # type: ignore[arg-type]
        campaign_id=None,
        underlying_symbol="QQQ" if intent == "roll" else "AAPL",
        legs=[
            ProposedLeg(
                symbol="QQQ   260828P00470000",
                instrument_type="Equity Option",
                action="Buy to Close",
                quantity=1,
            )
        ],
        order_type="Limit",
        time_in_force="Day",
        limit_price="0.15",
        quantity_unit=1,
        risk=RiskBlock(findings=findings, hard_block=hard),
        dry_run=DryRunBlock(status="ok", broker_order_id=None),
        created_at=utcnow(),
    )


def test_hard_block_is_avoid_and_not_sendable():
    blocked = _ticket("roll", True)
    open_ok = _ticket("close", False)
    ranked = deterministic_rank([blocked, open_ok])
    by_id = {t.ticket_id: t for t in ranked}
    assert by_id[blocked.ticket_id].analyst_stance == "avoid"
    assert by_id[open_ok.ticket_id].analyst_stance in {"prefer", "acceptable"}
    assert blocked.risk.hard_block is True
