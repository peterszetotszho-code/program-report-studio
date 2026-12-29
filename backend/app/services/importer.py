"""CSV/XLSX import with per-row validation and error recording."""

from __future__ import annotations

import csv
import hashlib
import io
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

from ..db import utc_now
from .audit import log_audit
from .validation import parse_iso_date, parse_nonnegative_int, parse_nonnegative_number

MAX_FILE_BYTES = 5 * 1024 * 1024
REQUIRED_HEADERS = ("日期", "活動名稱", "類別", "參加人數", "義工人數", "義工時數", "備註")
SUPPORTED_EXTENSIONS = (".csv", ".xlsx")


class ImportFileError(Exception):
    """A whole-file import failure (maps to an HTTP 4xx in the route)."""

    def __init__(self, detail: str, status_code: int = 422) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def _cell_text(value: Any) -> str:
    """Render a cell as trimmed text; blank for ``None``."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _date_text(value: Any) -> str:
    """Render a date cell as ``YYYY-MM-DD`` text."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return _cell_text(value)


def _read_csv(data: bytes) -> tuple[list[Any], list[tuple[int, list[Any]]]]:
    text: str | None = None
    for encoding in ("utf-8-sig", "gbk", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = data.decode("cp1252", errors="replace")

    all_rows = list(csv.reader(io.StringIO(text, newline="")))
    if not all_rows:
        return [], []
    header = all_rows[0]
    rows: list[tuple[int, list[Any]]] = []
    for offset, cells in enumerate(all_rows[1:], start=2):
        if not any(_cell_text(cell) for cell in cells):
            continue
        rows.append((offset, list(cells)))
    return header, rows


def _read_xlsx(data: bytes) -> tuple[list[Any], list[tuple[int, list[Any]]]]:
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several unrelated exception types
        raise ImportFileError("無法讀取 XLSX 檔案") from exc
    try:
        worksheet = workbook.active
        iterator = worksheet.iter_rows(values_only=True)
        header = list(next(iterator, ()))
        rows: list[tuple[int, list[Any]]] = []
        for row_number, cells in enumerate(iterator, start=2):
            cells_list = list(cells)
            if not any(_cell_text(cell) for cell in cells_list):
                continue
            rows.append((row_number, cells_list))
        return header, rows
    finally:
        workbook.close()


def import_file(conn: sqlite3.Connection, filename: str, data: bytes) -> dict:
    """Validate and persist an uploaded file, returning the import summary."""
    safe_name = filename.replace("\\", "/").rsplit("/", 1)[-1] or "upload"
    extension = Path(safe_name).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ImportFileError("只支援 CSV 或 XLSX 檔案")
    if len(data) > MAX_FILE_BYTES:
        raise ImportFileError("檔案大小不可超過 5 MB")

    file_hash = hashlib.sha256(data).hexdigest()
    duplicate = conn.execute("SELECT id FROM imports WHERE file_hash = ?", (file_hash,)).fetchone()
    if duplicate is not None:
        raise ImportFileError("此檔案已匯入過", status_code=409)

    header, rows = _read_csv(data) if extension == ".csv" else _read_xlsx(data)
    header_cells = [_cell_text(cell) for cell in header]
    missing = [name for name in REQUIRED_HEADERS if name not in header_cells]
    if missing:
        raise ImportFileError("缺少必要欄位: " + ", ".join(missing))
    if not rows:
        raise ImportFileError("檔案沒有資料列")

    index = {name: header_cells.index(name) for name in REQUIRED_HEADERS}

    valid_rows: list[tuple[str, str, str, int, int, float, str]] = []
    errors: list[dict[str, Any]] = []

    for row_number, cells in rows:
        def cell(name: str) -> Any:
            position = index[name]
            return cells[position] if position < len(cells) else None

        row_errors: list[dict[str, Any]] = []

        def add_error(column: str, message: str) -> None:
            row_errors.append({"row_number": row_number, "column": column, "message": message})

        raw_date = cell("日期")
        date_text = _date_text(raw_date)
        parsed_date: str | None = None
        if not date_text:
            add_error("日期", "日期為必填欄位")
        else:
            try:
                parsed_date = parse_iso_date(date_text).isoformat()
            except ValueError:
                add_error("日期", "日期格式無效，須為 YYYY-MM-DD")

        title = _cell_text(cell("活動名稱"))
        if not title:
            add_error("活動名稱", "活動名稱為必填欄位")

        category = _cell_text(cell("類別"))
        if not category:
            add_error("類別", "類別為必填欄位")

        participants_raw = cell("參加人數")
        participants_text = _cell_text(participants_raw)
        participants: int | None = None
        if not participants_text:
            add_error("參加人數", "參加人數為必填欄位")
        else:
            participants = parse_nonnegative_int(participants_raw)
            if participants is None:
                add_error("參加人數", "參加人數必須為非負整數")

        volunteers_raw = cell("義工人數")
        volunteers_text = _cell_text(volunteers_raw)
        volunteers: int | None = None
        if not volunteers_text:
            add_error("義工人數", "義工人數為必填欄位")
        else:
            volunteers = parse_nonnegative_int(volunteers_raw)
            if volunteers is None:
                add_error("義工人數", "義工人數必須為非負整數")

        hours_raw = cell("義工時數")
        hours_text = _cell_text(hours_raw)
        hours: float | None = None
        if not hours_text:
            add_error("義工時數", "義工時數為必填欄位")
        else:
            hours = parse_nonnegative_number(hours_raw)
            if hours is None:
                add_error("義工時數", "義工時數必須為非負數字")

        if (
            volunteers is not None
            and hours is not None
            and volunteers == 0
            and hours > 0
        ):
            add_error("義工時數", "義工人數為 0 但義工時數大於 0")

        notes = _cell_text(cell("備註"))

        if row_errors:
            errors.extend(row_errors)
            continue
        # Every row reaching this point has validated values for all columns.
        assert parsed_date is not None
        assert participants is not None and volunteers is not None and hours is not None
        valid_rows.append((parsed_date, title, category, participants, volunteers, hours, notes))

    now = utc_now()
    try:
        cursor = conn.execute(
            """
            INSERT INTO imports (filename, file_hash, total_rows, imported_rows, failed_rows, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (safe_name, file_hash, len(rows), len(valid_rows), len(rows) - len(valid_rows), now),
        )
        import_id = int(cursor.lastrowid)
        for parsed_date, title, category, participants, volunteers, hours, notes in valid_rows:
            conn.execute(
                """
                INSERT INTO activities
                    (date, title, category, participants, volunteers, volunteer_hours, notes, import_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (parsed_date, title, category, participants, volunteers, hours, notes, import_id, now),
            )
        for error in errors:
            conn.execute(
                "INSERT INTO import_errors (import_id, row_number, column, message) VALUES (?, ?, ?, ?)",
                (import_id, error["row_number"], error["column"], error["message"]),
            )
        log_audit(
            conn,
            "import.created",
            "staff",
            detail={
                "import_id": import_id,
                "filename": safe_name,
                "total_rows": len(rows),
                "imported_rows": len(valid_rows),
                "failed_rows": len(rows) - len(valid_rows),
            },
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "import_id": import_id,
        "filename": safe_name,
        "total_rows": len(rows),
        "imported_rows": len(valid_rows),
        "failed_rows": len(rows) - len(valid_rows),
        "errors": errors,
    }
