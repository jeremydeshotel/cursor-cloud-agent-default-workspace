from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

OCC_RE = re.compile(
    r"^([A-Z][A-Z0-9./]*)\s*(\d{6})([CP])(\d{8})$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedOccupancy:
    """Parsed OCC-2010 (or tastytrade spaced) equity option symbol."""

    root: str
    expiration: date
    option_type: str  # P or C
    strike: Decimal

    @property
    def is_put(self) -> bool:
        return self.option_type == "P"

    @property
    def is_call(self) -> bool:
        return self.option_type == "C"


def format_occ(root: str, expiration: date, option_type: str, strike: Decimal) -> str:
    """OCC-2010 symbol with a 6-character root pad (tastytrade spacing)."""
    put_call = option_type.upper()
    if put_call not in {"P", "C"}:
        raise ValueError(f"option_type must be P or C, got {option_type}")
    root_pad = root.upper().ljust(6)[:6]
    yymmdd = expiration.strftime("%y%m%d")
    strike_int = int((strike * Decimal("1000")).quantize(Decimal("1")))
    return f"{root_pad}{yymmdd}{put_call}{strike_int:08d}"


def parse_occ(symbol: str) -> ParsedOccupancy | None:
    compact = symbol.replace(" ", "").upper()
    match = OCC_RE.match(compact)
    if match is None:
        return None
    root, yymmdd, put_call, strike_raw = match.groups()
    expiration = datetime.strptime(yymmdd, "%y%m%d").date()
    strike = Decimal(strike_raw) / Decimal(1000)
    return ParsedOccupancy(
        root=root,
        expiration=expiration,
        option_type=put_call,
        strike=strike,
    )


def dte_on(expiration: date, as_of: date) -> int:
    return (expiration - as_of).days


def within_days(later: datetime, earlier: datetime, days: int) -> bool:
    return later - earlier <= timedelta(days=days) and later >= earlier
