"""Word (.docx) export: approval gate, headers and document contents."""

from __future__ import annotations

from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient

from conftest import seed_standard_activities

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _generate(client: TestClient) -> dict:
    response = client.post(
        "/api/reports/generate",
        json={"from": "2026-01-01", "to": "2026-01-31"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _approve(client: TestClient, report_id: int) -> None:
    response = client.post(
        f"/api/reports/{report_id}/approve", json={"approved_by": "陳主任"}
    )
    assert response.status_code == 200, response.text


def test_draft_export_is_rejected_409(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    report = _generate(demo_client)
    response = demo_client.get(f"/api/reports/{report['id']}/export.docx")
    assert response.status_code == 409
    assert response.json() == {"detail": "請先批准報告再匯出"}


def test_missing_report_export_404(demo_client: TestClient) -> None:
    response = demo_client.get("/api/reports/999/export.docx")
    assert response.status_code == 404
    assert response.json()["detail"]


def _row_value(document: Document, label: str) -> str | None:
    """Find ``label`` in a table row and return the next cell's text."""
    for table in document.tables:
        for row in table.rows:
            texts = [cell.text.strip() for cell in row.cells]
            if label in texts:
                index = texts.index(label)
                if index + 1 < len(texts):
                    return texts[index + 1]
    return None


def test_approved_report_exports_valid_docx(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    report = _generate(demo_client)
    _approve(demo_client, report["id"])

    response = demo_client.get(f"/api/reports/{report['id']}/export.docx")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == DOCX_MEDIA_TYPE
    assert (
        response.headers["content-disposition"]
        == f'attachment; filename="report-{report["id"]}.docx"'
    )

    # Must be a real, parseable Word document.
    document = Document(BytesIO(response.content))
    paragraph_texts = [paragraph.text for paragraph in document.paragraphs]
    all_text = "\n".join(
        paragraph_texts
        + [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    )

    # Title.
    assert report["title"] in all_text
    assert report["title"] in paragraph_texts
    # Every section heading and paragraph.
    for section in report["content"]["sections"]:
        assert section["heading"] in paragraph_texts
        for paragraph in section["paragraphs"]:
            assert paragraph in paragraph_texts
    # Statistics table labels and their values (totals for the standard seed).
    assert _row_value(document, "活動數目") == "2"
    assert _row_value(document, "服務人次") == "20"
    assert _row_value(document, "義工人次") == "4"
    assert _row_value(document, "義工時數") == "6.5"

    # Export is audited against the report.
    audit = demo_client.get("/api/audit-log", params={"report_id": report["id"]}).json()
    exported = [entry for entry in audit if entry["action"] == "report.exported"]
    assert len(exported) == 1
    assert exported[0]["report_id"] == report["id"]
