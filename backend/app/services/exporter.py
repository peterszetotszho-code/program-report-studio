"""Word (.docx) export for approved reports."""

from __future__ import annotations

import io
from typing import Any

from docx import Document

from .validation import format_number

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def build_report_docx(report: dict[str, Any]) -> bytes:
    """Render a serialised report object to docx bytes."""
    document = Document()
    document.add_heading(report["title"], level=1)
    document.add_paragraph(f"報告期間：{report['period_start']} 至 {report['period_end']}")

    totals = report["data_snapshot"]["stats"]["totals"]
    table = document.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    header_cells = table.rows[0].cells
    header_cells[0].text = "指標"
    header_cells[1].text = "數值"
    for label, value in (
        ("活動數目", totals["activities"]),
        ("服務人次", totals["attendee_visits"]),
        ("義工人次", totals["volunteers"]),
        ("義工時數", totals["volunteer_hours"]),
    ):
        cells = table.add_row().cells
        cells[0].text = label
        cells[1].text = format_number(value)

    for section in report["content"]["sections"]:
        document.add_heading(section["heading"], level=2)
        for paragraph in section["paragraphs"]:
            document.add_paragraph(paragraph)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
