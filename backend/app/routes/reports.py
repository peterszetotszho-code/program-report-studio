"""Report generation, editing, approval and export endpoints."""

from __future__ import annotations

import json
import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..db import get_db, utc_now
from ..schemas import ApproveRequest, ReportGenerateRequest, ReportUpdateRequest
from ..services.audit import log_audit
from ..services.exporter import DOCX_MEDIA_TYPE, build_report_docx
from ..services.number_check import run_number_checks
from ..services.report_agent import (
    DeepSeekClient,
    build_demo_content,
    build_messages,
    parse_llm_output,
    validate_content,
)
from ..services.stats import build_snapshot

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reports", tags=["reports"])


def serialize_report(row: sqlite3.Row) -> dict:
    """Convert a ``reports`` row to the public report object shape."""
    return {
        "id": row["id"],
        "period_start": row["period_start"],
        "period_end": row["period_end"],
        "title": row["title"],
        "status": row["status"],
        "content": json.loads(row["content_json"]),
        "checks": json.loads(row["checks_json"]),
        "data_snapshot": json.loads(row["data_snapshot"]),
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "approved_by": row["approved_by"],
        "approved_at": row["approved_at"],
    }


def _require_report(conn: sqlite3.Connection, report_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到報告")
    return row


def _resolve_llm_client(request: Request) -> object:
    """Pick the injected client or a DeepSeek client; 503 when neither is configured."""
    state = request.app.state
    if state.llm_client is not None:
        return state.llm_client
    settings = state.settings
    if not settings.deepseek_api_key:
        raise HTTPException(status_code=503, detail="未設定 DEEPSEEK_API_KEY")
    return DeepSeekClient(
        api_key=settings.deepseek_api_key,
        model=settings.deepseek_model,
        base_url=settings.deepseek_base_url,
    )


@router.post("/generate")
def generate_report(
    payload: ReportGenerateRequest,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Generate a draft report from a frozen snapshot using the demo template or an LLM."""
    settings = request.app.state.settings
    date_from = payload.period_start
    date_to = payload.period_end
    snapshot = build_snapshot(conn, date_from, date_to)
    if not snapshot["activities"]:
        raise HTTPException(status_code=422, detail="此期間沒有活動記錄")

    title = (payload.title or "").strip() or f"{date_from} 至 {date_to} 服務報告"
    actor = (payload.actor or "").strip() or "staff"

    if settings.demo_mode:
        content = build_demo_content(snapshot)
    else:
        client = _resolve_llm_client(request)
        messages = build_messages(snapshot, title)
        try:
            raw_output = client.complete(messages)  # type: ignore[attr-defined]
        except Exception as exc:
            logger.exception("LLM report generation failed")
            raise HTTPException(status_code=502, detail="AI 服務暫時無法使用，請稍後再試") from exc
        try:
            content = parse_llm_output(raw_output)
        except ValueError as exc:
            raise HTTPException(status_code=502, detail="AI 回傳格式無效，請重試") from exc

    checks = run_number_checks(content, snapshot, title)
    now = utc_now()
    try:
        cursor = conn.execute(
            """
            INSERT INTO reports
                (period_start, period_end, title, status, content_json, checks_json,
                 data_snapshot, version, created_at, updated_at, approved_by, approved_at)
            VALUES (?, ?, ?, 'draft', ?, ?, ?, 1, ?, ?, NULL, NULL)
            """,
            (
                date_from,
                date_to,
                title,
                json.dumps(content, ensure_ascii=False),
                json.dumps(checks, ensure_ascii=False),
                json.dumps(snapshot, ensure_ascii=False),
                now,
                now,
            ),
        )
        report_id = int(cursor.lastrowid)
        log_audit(
            conn,
            "report.generated",
            actor,
            report_id=report_id,
            detail={"period_start": date_from, "period_end": date_to, "version": 1},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return serialize_report(_require_report(conn, report_id))


@router.get("")
def list_reports(conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    """List reports newest first."""
    rows = conn.execute("SELECT * FROM reports ORDER BY created_at DESC, id DESC").fetchall()
    return [serialize_report(row) for row in rows]


@router.get("/{report_id}")
def get_report(report_id: int, conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Return one full report object."""
    return serialize_report(_require_report(conn, report_id))


@router.put("/{report_id}")
def update_report(
    report_id: int,
    payload: ReportUpdateRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Edit a draft report's title/content, recompute checks and bump its version."""
    row = _require_report(conn, report_id)
    if row["status"] == "approved":
        raise HTTPException(status_code=409, detail="已批准的報告不可修改")

    title = row["title"]
    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="報告標題不可為空")

    content = json.loads(row["content_json"])
    if payload.content is not None:
        try:
            content = validate_content(payload.content)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="報告內容格式無效") from exc

    snapshot = json.loads(row["data_snapshot"])
    checks = run_number_checks(content, snapshot, title)
    version = int(row["version"]) + 1
    now = utc_now()
    actor = (payload.actor or "").strip() or "staff"
    try:
        conn.execute(
            """
            UPDATE reports
            SET title = ?, content_json = ?, checks_json = ?, version = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                title,
                json.dumps(content, ensure_ascii=False),
                json.dumps(checks, ensure_ascii=False),
                version,
                now,
                report_id,
            ),
        )
        log_audit(conn, "report.edited", actor, report_id=report_id, detail={"version": version})
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return serialize_report(_require_report(conn, report_id))


@router.post("/{report_id}/approve")
def approve_report(
    report_id: int,
    payload: ApproveRequest,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Approve a draft report whose stored checks pass."""
    row = _require_report(conn, report_id)
    if row["status"] == "approved":
        raise HTTPException(status_code=409, detail="報告已批准")
    checks = json.loads(row["checks_json"])
    if not checks.get("passed"):
        raise HTTPException(status_code=409, detail="報告仍有數字與統計不符，請先修正")

    approved_by = payload.approved_by.strip()
    now = utc_now()
    try:
        conn.execute(
            """
            UPDATE reports
            SET status = 'approved', approved_by = ?, approved_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (approved_by, now, now, report_id),
        )
        log_audit(
            conn,
            "report.approved",
            approved_by,
            report_id=report_id,
            detail={"approved_by": approved_by},
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return serialize_report(_require_report(conn, report_id))


@router.get("/{report_id}/export.docx")
def export_report(report_id: int, conn: sqlite3.Connection = Depends(get_db)) -> Response:
    """Export an approved report as a Word document."""
    row = _require_report(conn, report_id)
    if row["status"] != "approved":
        raise HTTPException(status_code=409, detail="請先批准報告再匯出")

    document = build_report_docx(serialize_report(row))
    log_audit(
        conn,
        "report.exported",
        "staff",
        report_id=report_id,
        detail={"format": "docx", "filename": f"report-{report_id}.docx"},
    )
    conn.commit()
    return Response(
        content=document,
        media_type=DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="report-{report_id}.docx"'},
    )
