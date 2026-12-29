"""Number check: every number in report prose must come from the stored snapshot."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

NUMBER_RE = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")
_DATE_COMPONENT_FIELDS = ("from", "to")
_ACTIVITY_NUMERIC_FIELDS = ("participants", "volunteers", "volunteer_hours")
_ACTIVITY_TEXT_FIELDS = ("title", "notes", "category")


def canonical_number(raw: str | int | float | Decimal) -> str:
    """Normalise a number to a canonical string (commas stripped, trailing zeros dropped)."""
    text = str(raw).replace(",", "").strip()
    try:
        value = Decimal(text)
    except InvalidOperation:
        return text
    normalised = format(value.normalize(), "f")
    if normalised in {"-0", ""}:
        return "0"
    return normalised


def _add_numeric(allowed: set[str], value: Any) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float, Decimal)):
        allowed.add(canonical_number(value))


def _add_date_components(allowed: set[str], value: Any) -> None:
    if not isinstance(value, str):
        return
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return
    for component in (parsed.year, parsed.month, parsed.day):
        allowed.add(str(component))


def _add_text_numbers(allowed: set[str], value: Any) -> None:
    if not isinstance(value, str):
        return
    for token in NUMBER_RE.findall(value):
        allowed.add(canonical_number(token))


def collect_allowed_numbers(snapshot: dict, title: str | None = None) -> set[str]:
    """Collect every canonical number a report about this snapshot may mention."""
    allowed: set[str] = set()

    stats = snapshot.get("stats") or {}
    totals = stats.get("totals") or {}
    for value in totals.values():
        _add_numeric(allowed, value)

    by_month = stats.get("by_month") or []
    by_category = stats.get("by_category") or []
    for row in list(by_month) + list(by_category):
        if not isinstance(row, dict):
            continue
        for value in row.values():
            _add_numeric(allowed, value)

    activities = snapshot.get("activities") or []
    for activity in activities:
        if not isinstance(activity, dict):
            continue
        for field in _ACTIVITY_NUMERIC_FIELDS:
            _add_numeric(allowed, activity.get(field))
        _add_date_components(allowed, activity.get("date"))
        for field in _ACTIVITY_TEXT_FIELDS:
            _add_text_numbers(allowed, activity.get(field))

    period = snapshot.get("period") or {}
    for field in _DATE_COMPONENT_FIELDS:
        _add_date_components(allowed, period.get(field))

    _add_text_numbers(allowed, title)

    for count in (len(by_month), len(by_category), len(activities)):
        allowed.add(str(count))

    return allowed


def run_number_checks(content: dict, snapshot: dict, title: str | None = None) -> dict:
    """Flag Arabic number tokens in paragraph text that are absent from the snapshot."""
    allowed = collect_allowed_numbers(snapshot, title)
    mismatches: list[dict[str, Any]] = []
    for section_index, section in enumerate(content.get("sections", [])):
        for paragraph_index, paragraph in enumerate(section.get("paragraphs", [])):
            for token in NUMBER_RE.findall(paragraph):
                if canonical_number(token) not in allowed:
                    mismatches.append(
                        {
                            "section_index": section_index,
                            "paragraph_index": paragraph_index,
                            "number": token,
                            "message": f"數字 {token} 不在統計資料中",
                        }
                    )
    return {"passed": len(mismatches) == 0, "mismatches": mismatches}
