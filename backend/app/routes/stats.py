"""Statistics endpoint."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import get_db
from ..services.stats import build_summary
from ..services.validation import normalize_optional_date

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("/summary")
def get_stats_summary(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Return totals plus monthly and per-category aggregates for an optional period."""
    try:
        from_date = normalize_optional_date(date_from)
        to_date = normalize_optional_date(date_to)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return build_summary(conn, from_date, to_date)
