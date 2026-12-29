"""CSV/XLSX import endpoints."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ..db import get_db
from ..services.importer import ImportFileError, import_file

router = APIRouter(prefix="/api/imports", tags=["imports"])


@router.post("")
async def create_import(file: UploadFile = File(...), conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """Import an uploaded spreadsheet, recording per-row validation errors."""
    data = await file.read()
    filename = file.filename or "upload"
    try:
        return import_file(conn, filename, data)
    except ImportFileError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("")
def list_imports(conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    """List imports newest first."""
    rows = conn.execute(
        "SELECT id, filename, total_rows, imported_rows, failed_rows, created_at "
        "FROM imports ORDER BY created_at DESC, id DESC"
    ).fetchall()
    return [dict(row) for row in rows]
