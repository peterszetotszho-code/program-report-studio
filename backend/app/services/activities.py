"""Activity row serialisation shared by routes and the report snapshot."""

from __future__ import annotations

import sqlite3


def activity_to_dict(row: sqlite3.Row) -> dict:
    """Convert an ``activities`` row to the public API shape."""
    return {
        "id": row["id"],
        "date": row["date"],
        "title": row["title"],
        "category": row["category"],
        "participants": row["participants"],
        "volunteers": row["volunteers"],
        "volunteer_hours": float(row["volunteer_hours"]),
        "notes": row["notes"] or "",
        "import_id": row["import_id"],
        "created_at": row["created_at"],
    }
