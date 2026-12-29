"""Shared date/number parsing and formatting helpers."""

from __future__ import annotations

import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NON_NEGATIVE_INT_RE = re.compile(r"^\d+$")


def parse_iso_date(value: str) -> date:
    """Parse a strict ``YYYY-MM-DD`` date or raise ``ValueError``."""
    if not isinstance(value, str) or not ISO_DATE_RE.fullmatch(value.strip()):
        raise ValueError("日期格式無效，須為 YYYY-MM-DD")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError("日期格式無效，須為 YYYY-MM-DD") from exc


def normalize_optional_date(value: str | None) -> str | None:
    """Validate an optional filter date; blank strings mean "no filter"."""
    if value is None:
        return None
    if value.strip() == "":
        return None
    return parse_iso_date(value).isoformat()


def parse_nonnegative_int(value: Any) -> int | None:
    """Parse a non-negative integer cell value; return ``None`` when invalid.

    Accepts ints, integral floats (as produced by openpyxl) and digit strings.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return None
        return int(value) if value >= 0 else None
    if isinstance(value, str):
        text = value.strip()
        if not _NON_NEGATIVE_INT_RE.fullmatch(text):
            return None
        return int(text)
    return None


def parse_nonnegative_number(value: Any) -> float | None:
    """Parse a non-negative, finite number; decimals allowed.

    Returns ``None`` when the value is missing or not a valid non-negative number.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number) or number < 0:
            return None
        return number
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            decimal_value = Decimal(text)
        except InvalidOperation:
            return None
        if not decimal_value.is_finite() or decimal_value < 0:
            return None
        number = float(decimal_value)
        if not math.isfinite(number):
            return None
        return number
    return None


def format_number(value: int | float) -> str:
    """Format a number without unnecessary trailing zeros (``12.5``, ``30``)."""
    if isinstance(value, bool):
        return str(value)
    try:
        decimal_value = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    if not decimal_value.is_finite():
        return str(value)
    text = format(decimal_value.normalize(), "f")
    if text in {"-0", ""}:
        return "0"
    return text
