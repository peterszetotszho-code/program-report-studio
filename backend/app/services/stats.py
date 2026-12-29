"""SQL-aggregated statistics and report data snapshots."""

from __future__ import annotations

import sqlite3

from ..db import utc_now
from .activities import activity_to_dict


def _period_filter(date_from: str | None, date_to: str | None) -> tuple[str, list[str]]:
    clauses: list[str] = []
    params: list[str] = []
    if date_from:
        clauses.append("date >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("date <= ?")
        params.append(date_to)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


def query_stats(
    conn: sqlite3.Connection,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict:
    """Compute totals and grouped aggregates in SQLite for an inclusive period."""
    where, params = _period_filter(date_from, date_to)

    totals_row = conn.execute(
        f"""
        SELECT COUNT(*) AS activities,
               COALESCE(SUM(participants), 0) AS attendee_visits,
               COALESCE(SUM(volunteers), 0) AS volunteers,
               COALESCE(SUM(volunteer_hours), 0) AS volunteer_hours
        FROM activities{where}
        """,
        params,
    ).fetchone()

    by_month_rows = conn.execute(
        f"""
        SELECT substr(date, 1, 7) AS month,
               COUNT(*) AS activities,
               COALESCE(SUM(participants), 0) AS attendee_visits,
               COALESCE(SUM(volunteer_hours), 0) AS volunteer_hours
        FROM activities{where}
        GROUP BY substr(date, 1, 7)
        ORDER BY month ASC
        """,
        params,
    ).fetchall()

    by_category_rows = conn.execute(
        f"""
        SELECT category,
               COUNT(*) AS activities,
               COALESCE(SUM(participants), 0) AS attendee_visits,
               COALESCE(SUM(volunteer_hours), 0) AS volunteer_hours
        FROM activities{where}
        GROUP BY category
        ORDER BY category ASC
        """,
        params,
    ).fetchall()

    return {
        "totals": {
            "activities": int(totals_row["activities"]),
            "attendee_visits": int(totals_row["attendee_visits"]),
            "volunteers": int(totals_row["volunteers"]),
            "volunteer_hours": round(float(totals_row["volunteer_hours"]), 2),
        },
        "by_month": [
            {
                "month": row["month"],
                "activities": int(row["activities"]),
                "attendee_visits": int(row["attendee_visits"]),
                "volunteer_hours": round(float(row["volunteer_hours"]), 2),
            }
            for row in by_month_rows
        ],
        "by_category": [
            {
                "category": row["category"],
                "activities": int(row["activities"]),
                "attendee_visits": int(row["attendee_visits"]),
                "volunteer_hours": round(float(row["volunteer_hours"]), 2),
            }
            for row in by_category_rows
        ],
    }


def build_summary(
    conn: sqlite3.Connection,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict:
    """Return the ``/api/stats/summary`` payload."""
    stats = query_stats(conn, date_from, date_to)
    return {"period": {"from": date_from, "to": date_to}, **stats}


def build_snapshot(conn: sqlite3.Connection, date_from: str, date_to: str) -> dict:
    """Freeze stats plus activity records for a report period."""
    stats = query_stats(conn, date_from, date_to)
    rows = conn.execute(
        "SELECT * FROM activities WHERE date >= ? AND date <= ? ORDER BY date ASC, id ASC",
        (date_from, date_to),
    ).fetchall()
    return {
        "period": {"from": date_from, "to": date_to},
        "stats": stats,
        "activities": [activity_to_dict(row) for row in rows],
        "generated_at": utc_now(),
    }
