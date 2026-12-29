"""Audit-log endpoint."""

from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db

router = APIRouter(prefix="/api/audit-log", tags=["audit"])

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


@router.get("")
def list_audit_log(
    report_id: str | None = None,
    limit: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    """List audit entries newest first, optionally filtered by report and capped at 200."""
    parsed_report_id: int | None = None
    if report_id is not None and report_id.strip():
        try:
            parsed_report_id = int(report_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="report_id 必須為整數") from exc

    parsed_limit = DEFAULT_LIMIT
    if limit is not None and limit.strip():
        try:
            parsed_limit = int(limit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="limit 必須為正整數") from exc
        if parsed_limit < 1:
            raise HTTPException(status_code=422, detail="limit 必須為正整數")
    parsed_limit = min(parsed_limit, MAX_LIMIT)

    if parsed_report_id is None:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY timestamp DESC, id DESC LIMIT ?",
            (parsed_limit,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE report_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?",
            (parsed_report_id, parsed_limit),
        ).fetchall()

    entries: list[dict] = []
    for row in rows:
        try:
            detail = json.loads(row["detail"]) if row["detail"] else None
        except (TypeError, ValueError):
            detail = None
        entries.append(
            {
                "id": row["id"],
                "report_id": row["report_id"],
                "action": row["action"],
                "actor": row["actor"],
                "timestamp": row["timestamp"],
                "detail": detail,
            }
        )
    return entries
