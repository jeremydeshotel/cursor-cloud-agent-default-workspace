from __future__ import annotations

from tastydesk.analyst.schema import AnalystStance, ProposedTicket
from tastydesk.config import DeskConfig


def _stance_for(ticket: ProposedTicket) -> AnalystStance:
    if ticket.risk.hard_block:
        return "avoid"
    warns = [f for f in ticket.risk.findings if f.severity == "warn"]
    if any(f.rule_id in {"short_delta", "dte_manage", "credit_captured"} for f in warns):
        return "acceptable"
    return "prefer"


def deterministic_rank(tickets: list[ProposedTicket]) -> list[ProposedTicket]:
    """Rank tickets without an LLM. hard_block can only be explained as avoid."""

    def score(ticket: ProposedTicket) -> tuple[int, int, str]:
        stance = _stance_for(ticket)
        stance_rank = {"prefer": 0, "acceptable": 1, "avoid": 2}[stance]
        return (stance_rank, len(ticket.risk.findings), ticket.underlying_symbol)

    ordered = sorted(tickets, key=score)
    for index, ticket in enumerate(ordered, start=1):
        ticket.analyst_rank = index
        ticket.analyst_stance = _stance_for(ticket)
        if ticket.analyst_stance == "avoid":
            blocks = [f.rule_id for f in ticket.risk.findings if f.severity == "hard_block"]
            ticket.notes.append(
                "Stance is avoid because the risk engine returned hard_block: " + ", ".join(blocks)
            )
    return ordered


def rank_tickets(tickets: list[ProposedTicket], config: DeskConfig) -> list[ProposedTicket]:
    """Optional LLM rank is skipped without ANALYST_API_KEY. LLM cannot relax hard_block."""
    ranked = deterministic_rank(tickets)
    if not config.analyst_api_key:
        return ranked
    # A live model would only re-order prefer/acceptable rows. hard_block stays avoid.
    for ticket in ranked:
        if ticket.risk.hard_block:
            ticket.analyst_stance = "avoid"
    return ranked
