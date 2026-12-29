"""Activity CRUD endpoints."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ..db import get_db, utc_now
from ..schemas import ActivityPayload
from ..services.activities import activity_to_dict
from ..services.audit import log_audit
from ..services.validation import normalize_optional_date

router = APIRouter(prefix="/api/activities", tags=["activities"])


def _require_activity(conn: sqlite3.Connection, activity_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM activities WHERE id = ?", (activity_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到活動記錄")
    return row


@router.get("")
def list_activities(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    category: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    """List activities newest first, with optional inclusive date and category filters."""
    try:
        from_date = normalize_optional_date(date_from)
        to_date = normalize_optional_date(date_to)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    clauses: list[str] = []
    params: list[str] = []
    if from_date:
        clauses.append("date >= ?")
        params.append(from_date)
    if to_date:
        clauses.append("date <= ?")
        params.append(to_date)
    if category is not None and category.strip():
        clauses.append("category = ?")
        params.append(category.strip())

    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM activities{where} ORDER BY date DESC, id DESC", params
    ).fetchall()
    return [activity_to_dict(row) for row in rows]


@router.post("", status_code=201)
def create_activity(payload: ActivityPayload, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Create an activity record."""
    cursor = conn.execute(
        """
        INSERT INTO activities
            (date, title, category, participants, volunteers, volunteer_hours, notes, import_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?)
        """,
        (
            payload.date,
            payload.title,
            payload.category,
            payload.participants,
            payload.volunteers,
            payload.volunteer_hours,
            payload.notes,
            utc_now(),
        ),
    )
    activity_id = int(cursor.lastrowid)
    log_audit(
        conn,
        "activity.created",
        "staff",
        detail={"activity_id": activity_id, "title": payload.title, "date": payload.date},
    )
    conn.commit()
    return activity_to_dict(_require_activity(conn, activity_id))


@router.put("/{activity_id}")
def update_activity(
    activity_id: int,
    payload: ActivityPayload,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Replace an existing activity's fields."""
    _require_activity(conn, activity_id)
    conn.execute(
        """
        UPDATE activities
        SET date = ?, title = ?, category = ?, participants = ?, volunteers = ?,
            volunteer_hours = ?, notes = ?
        WHERE id = ?
        """,
        (
            payload.date,
            payload.title,
            payload.category,
            payload.participants,
            payload.volunteers,
            payload.volunteer_hours,
            payload.notes,
            activity_id,
        ),
    )
    log_audit(
        conn,
        "activity.updated",
        "staff",
        detail={"activity_id": activity_id, "title": payload.title, "date": payload.date},
    )
    conn.commit()
    return activity_to_dict(_require_activity(conn, activity_id))


@router.delete("/{activity_id}", status_code=204)
def delete_activity(activity_id: int, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Delete an activity record."""
    row = _require_activity(conn, activity_id)
    conn.execute("DELETE FROM activities WHERE id = ?", (activity_id,))
    log_audit(
        conn,
        "activity.deleted",
        "staff",
        detail={"activity_id": activity_id, "title": row["title"], "date": row["date"]},
    )
    conn.commit()
    return Response(status_code=204)
