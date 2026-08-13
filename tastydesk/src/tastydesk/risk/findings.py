from __future__ import annotations

from typing import Any

from tastydesk.db.models import Finding, Severity


def finding(
    rule_id: str,
    severity: Severity,
    message: str,
    *,
    inputs: dict[str, Any],
    threshold: Any,
    actual: Any,
) -> Finding:
    return Finding(
        rule_id=rule_id,
        severity=severity,
        message=message,
        inputs=inputs,
        threshold=threshold,
        actual=actual,
    )
