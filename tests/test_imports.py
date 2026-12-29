"""CSV/XLSX import behaviour."""

from __future__ import annotations

import io
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from conftest import ERRORS_CSV, HEADERS, SAMPLE_CSV, csv_bytes

VALID_ROW = ["2026-01-05", "長者健康檢查日", "長者服務", "10", "2", "3.5", ""]


def upload(client: TestClient, filename: str, data: bytes, content_type: str | None = None):
    """POST a file through the multipart ``file`` field."""
    return client.post(
        "/api/imports",
        files={"file": (filename, data, content_type or "application/octet-stream")},
    )


def test_import_sample_csv_success(demo_client: TestClient) -> None:
    data = SAMPLE_CSV.read_bytes()
    response = upload(demo_client, "activities_sample.csv", data)
    assert response.status_code == 200, response.text
    body = response.json()
    assert isinstance(body["import_id"], int)
    assert body["filename"] == "activities_sample.csv"
    assert body["total_rows"] == 24
    assert body["imported_rows"] == 24
    assert body["failed_rows"] == 0
    assert body["errors"] == []

    imports = demo_client.get("/api/imports").json()
    assert imports[0]["id"] == body["import_id"]
    assert imports[0]["filename"] == "activities_sample.csv"
    assert imports[0]["total_rows"] == 24
    assert imports[0]["imported_rows"] == 24
    assert imports[0]["failed_rows"] == 0
    assert imports[0]["created_at"].endswith("Z")

    activities = demo_client.get("/api/activities").json()
    assert len(activities) == 24
    assert all(item["import_id"] == body["import_id"] for item in activities)
    assert activities[-1]["title"] == "長者健康檢查日"
    assert activities[-1]["date"] == "2026-01-05"

    audit = demo_client.get("/api/audit-log").json()
    created = [entry for entry in audit if entry["action"] == "import.created"]
    assert len(created) == 1
    assert created[0]["actor"] == "staff"
    assert created[0]["report_id"] is None
    assert created[0]["detail"]["imported_rows"] == 24
    assert created[0]["detail"]["failed_rows"] == 0
    assert created[0]["detail"]["total_rows"] == 24


def test_import_error_sample_records_row_numbers_and_messages(demo_client: TestClient) -> None:
    response = upload(demo_client, "activities_with_errors.csv", ERRORS_CSV.read_bytes())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_rows"] == 6
    assert body["imported_rows"] == 1
    assert body["failed_rows"] == 5
    assert len(body["errors"]) == 5

    errors = {(error["row_number"], error["column"]): error for error in body["errors"]}
    assert set(errors) == {
        (3, "參加人數"),
        (4, "義工時數"),
        (5, "日期"),
        (6, "活動名稱"),
        (7, "義工時數"),
    }
    assert errors[(4, "義工時數")]["message"] == "義工人數為 0 但義工時數大於 0"
    assert all(error["message"] for error in body["errors"])

    # Only the first (valid) row was stored, and no invalid row leaked in.
    activities = demo_client.get("/api/activities").json()
    assert len(activities) == 1
    assert activities[0]["date"] == "2026-01-05"
    assert activities[0]["title"] == "長者健康檢查日"
    assert activities[0]["participants"] == 42
    assert activities[0]["volunteer_hours"] == 18.0


def test_import_missing_headers_422(demo_client: TestClient) -> None:
    data = csv_bytes(
        [VALID_ROW[:5]],
        headers=["日期", "活動名稱", "參加人數", "義工人數", "義工時數"],
    )
    response = upload(demo_client, "missing.csv", data)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail.startswith("缺少必要欄位")
    assert "類別" in detail
    assert "備註" in detail


def test_import_header_only_csv_422(demo_client: TestClient) -> None:
    response = upload(demo_client, "empty.csv", csv_bytes([]))
    assert response.status_code == 422
    assert response.json() == {"detail": "檔案沒有資料列"}


def test_import_zero_byte_file_422(demo_client: TestClient) -> None:
    response = upload(demo_client, "zero.csv", b"")
    assert response.status_code == 422
    assert response.json()["detail"]


@pytest.mark.parametrize(("filename", "data"), [("notes.txt", b"hello"), ("legacy.xls", b"abc")])
def test_import_unsupported_extension_422(
    demo_client: TestClient, filename: str, data: bytes
) -> None:
    response = upload(demo_client, filename, data)
    assert response.status_code == 422
    assert response.json()["detail"]


def test_import_oversize_file_422(demo_client: TestClient) -> None:
    response = upload(demo_client, "huge.csv", b"a" * (5 * 1024 * 1024 + 1))
    assert response.status_code == 422
    assert response.json()["detail"]


def test_import_duplicate_file_409(demo_client: TestClient) -> None:
    data = SAMPLE_CSV.read_bytes()
    first = upload(demo_client, "first.csv", data)
    assert first.status_code == 200

    # Same bytes under a different filename must still be treated as a duplicate.
    second = upload(demo_client, "renamed.csv", data)
    assert second.status_code == 409
    assert second.json() == {"detail": "此檔案已匯入過"}

    assert len(demo_client.get("/api/imports").json()) == 1
    assert len(demo_client.get("/api/activities").json()) == 24


def test_list_imports_newest_first(demo_client: TestClient) -> None:
    first = upload(demo_client, "first.csv", csv_bytes([VALID_ROW])).json()
    second_row = ["2026-01-06", "活動二", "長者服務", "5", "1", "2", ""]
    second = upload(demo_client, "second.csv", csv_bytes([second_row])).json()
    imports = demo_client.get("/api/imports").json()
    assert [entry["id"] for entry in imports] == [second["import_id"], first["import_id"]]


def test_import_xlsx_with_datetime_and_date_cells(demo_client: TestClient) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(HEADERS)
    sheet.append([datetime(2026, 1, 5), "長者健康檢查日", "長者服務", 10, 2, 3.5, "備註文字"])
    sheet.append([date(2026, 1, 6), "青少年工作坊", "青少年服務", 5, 1, 2, None])
    sheet.append([datetime(2026, 1, 7), "壞資料", "長者服務", "abc", 2, 3, None])
    buffer = io.BytesIO()
    workbook.save(buffer)

    response = upload(demo_client, "activities.xlsx", buffer.getvalue())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_rows"] == 3
    assert body["imported_rows"] == 2
    assert body["failed_rows"] == 1
    assert body["errors"][0]["row_number"] == 4
    assert body["errors"][0]["column"] == "參加人數"

    activities = demo_client.get("/api/activities").json()
    assert [item["date"] for item in sorted(activities, key=lambda a: a["date"])] == [
        "2026-01-05",
        "2026-01-06",
    ]
    by_title = {item["title"]: item for item in activities}
    assert by_title["長者健康檢查日"]["volunteer_hours"] == 3.5
    assert by_title["青少年工作坊"]["notes"] == ""


def test_import_trims_header_and_cell_whitespace(demo_client: TestClient) -> None:
    headers = [f" {name} " for name in HEADERS]
    row = [" 2026-01-05 ", " 長者健康檢查日 ", " 長者服務 ", " 10 ", " 2 ", " 3.5 ", " 備註文字 "]
    response = upload(demo_client, "padded.csv", csv_bytes([row], headers=headers))
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["imported_rows"], body["failed_rows"]) == (1, 0)

    activity = demo_client.get("/api/activities").json()[0]
    assert activity["date"] == "2026-01-05"
    assert activity["title"] == "長者健康檢查日"
    assert activity["category"] == "長者服務"
    assert activity["participants"] == 10
    assert activity["volunteers"] == 2
    assert activity["volunteer_hours"] == 3.5
    assert activity["notes"] == "備註文字"


def test_import_gbk_encoded_csv(demo_client: TestClient) -> None:
    response = upload(demo_client, "gbk.csv", csv_bytes([VALID_ROW], encoding="gbk"))
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["imported_rows"], body["failed_rows"]) == (1, 0)
    assert demo_client.get("/api/activities").json()[0]["title"] == "長者健康檢查日"


@pytest.mark.parametrize(
    ("row", "column"),
    [
        (["2026/01/05", "活動", "長者服務", "10", "2", "3", ""], "日期"),
        (["2026-02-30", "活動", "長者服務", "10", "2", "3", ""], "日期"),
        (["", "活動", "長者服務", "10", "2", "3", ""], "日期"),
        (["2026-01-05", "活動", "長者服務", "1.5", "2", "3", ""], "參加人數"),
        (["2026-01-05", "活動", "長者服務", "-1", "2", "3", ""], "參加人數"),
        (["2026-01-05", "活動", "長者服務", "文字", "2", "3", ""], "參加人數"),
        (["2026-01-05", "活動", "長者服務", "", "2", "3", ""], "參加人數"),
        (["2026-01-05", "活動", "長者服務", "10", "1.5", "3", ""], "義工人數"),
        (["2026-01-05", "活動", "長者服務", "10", "-1", "3", ""], "義工人數"),
        (["2026-01-05", "活動", "長者服務", "10", "2", "abc", ""], "義工時數"),
        (["2026-01-05", "活動", "長者服務", "10", "2", "-3", ""], "義工時數"),
        (["2026-01-05", "活動", "長者服務", "10", "2", "", ""], "義工時數"),
        (["2026-01-05", "", "長者服務", "10", "2", "3", ""], "活動名稱"),
        (["2026-01-05", "活動", "", "10", "2", "3", ""], "類別"),
    ],
)
def test_import_row_validation_errors(
    demo_client: TestClient, row: list[str], column: str
) -> None:
    response = upload(demo_client, "bad.csv", csv_bytes([row]))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_rows"] == 1
    assert body["imported_rows"] == 0
    assert body["failed_rows"] == 1
    assert len(body["errors"]) == 1
    error = body["errors"][0]
    assert error["row_number"] == 2
    assert error["column"] == column
    assert error["message"]
    assert demo_client.get("/api/activities").json() == []


def test_import_cross_field_rule_exact_message(demo_client: TestClient) -> None:
    row = ["2026-01-05", "活動", "長者服務", "10", "0", "3.5", ""]
    response = upload(demo_client, "cross.csv", csv_bytes([row]))
    assert response.status_code == 200
    body = response.json()
    assert body["imported_rows"] == 0
    assert body["errors"] == [
        {
            "row_number": 2,
            "column": "義工時數",
            "message": "義工人數為 0 但義工時數大於 0",
        }
    ]


def test_import_optional_notes_and_zero_boundaries(demo_client: TestClient) -> None:
    rows = [
        ["2026-01-05", "活動一", "長者服務", "10", "2", "3.5", ""],
        ["2026-01-06", "活動二", "長者服務", "10", "2", "3.5", " 有備註 "],
        # Zero volunteers with zero hours is allowed; zero participants is allowed.
        ["2026-01-07", "活動三", "長者服務", "0", "0", "0", ""],
    ]
    response = upload(demo_client, "notes.csv", csv_bytes(rows))
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["total_rows"], body["imported_rows"], body["failed_rows"]) == (3, 3, 0)
    by_title = {item["title"]: item for item in demo_client.get("/api/activities").json()}
    assert by_title["活動一"]["notes"] == ""
    assert by_title["活動二"]["notes"] == "有備註"
    assert by_title["活動三"]["participants"] == 0
    assert by_title["活動三"]["volunteers"] == 0
    assert by_title["活動三"]["volunteer_hours"] == 0
