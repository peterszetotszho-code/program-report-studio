"""Audit-log persistence."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..db import utc_now


def log_audit(
    conn: sqlite3.Connection,
    action: str,
    actor: str,
    *,
    report_id: int | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Insert an audit row; the caller owns the transaction/commit."""
    conn.execute(
        "INSERT INTO audit_log (report_id, action, actor, timestamp, detail) VALUES (?, ?, ?, ?, ?)",
        (
            report_id,
            action,
            actor,
            utc_now(),
            json.dumps(detail if detail is not None else {}, ensure_ascii=False),
        ),
    )
