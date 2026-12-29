"""Audit log: action coverage, newest-first order and report filtering."""

from __future__ import annotations

from fastapi.testclient import TestClient

from conftest import (
    SAMPLE_CSV,
    FakeLLM,
    activity,
    create_activity,
    four_section_content,
    seed_standard_activities,
)



def test_audit_records_import_and_activity_actions(demo_client: TestClient) -> None:
    upload = demo_client.post(
        "/api/imports", files={"file": ("sample.csv", SAMPLE_CSV.read_bytes(), "text/csv")}
    )
    assert upload.status_code == 200, upload.text

    created = create_activity(demo_client)
    update = demo_client.put(
        f"/api/activities/{created['id']}", json=activity(title="更新後活動")
    )
    assert update.status_code == 200
    delete = demo_client.delete(f"/api/activities/{created['id']}")
    assert delete.status_code == 204

    entries = demo_client.get("/api/audit-log").json()
    assert [entry["action"] for entry in entries[:4]] == [
        "activity.deleted",
        "activity.updated",
        "activity.created",
        "import.created",
    ]
    assert all(isinstance(entry["detail"], dict) for entry in entries)
    assert all(entry["timestamp"].endswith("Z") for entry in entries)
    assert all(entry["report_id"] is None for entry in entries)

    import_entry = next(entry for entry in entries if entry["action"] == "import.created")
    assert import_entry["actor"] == "staff"
    assert import_entry["detail"]["imported_rows"] == 24
    assert import_entry["detail"]["failed_rows"] == 0

    # Default limit and explicit limit are honoured, returning the newest entry.
    limited = demo_client.get("/api/audit-log", params={"limit": 1}).json()
    assert len(limited) == 1
    assert limited[0]["id"] == entries[0]["id"]


def test_audit_records_report_actions_and_filters_by_report_id(
    api_client: TestClient, llm: FakeLLM
) -> None:
    activities = seed_standard_activities(api_client)
    llm.content = four_section_content(cited=[item["id"] for item in activities])

    generate = api_client.post(
        "/api/reports/generate", json={"from": "2026-01-01", "to": "2026-01-31"}
    )
    assert generate.status_code == 200
    report_id = generate.json()["id"]

    edit = api_client.put(
        f"/api/reports/{report_id}",
        json={"content": four_section_content(cited=[item["id"] for item in activities])},
    )
    assert edit.status_code == 200
    approve = api_client.post(
        f"/api/reports/{report_id}/approve", json={"approved_by": "陳主任"}
    )
    assert approve.status_code == 200
    export = api_client.get(f"/api/reports/{report_id}/export.docx")
    assert export.status_code == 200

    all_entries = api_client.get("/api/audit-log").json()
    all_actions = {entry["action"] for entry in all_entries}
    assert {"report.generated", "report.edited", "report.approved", "report.exported"} <= all_actions
    assert "activity.created" in all_actions

    filtered = api_client.get("/api/audit-log", params={"report_id": report_id}).json()
    assert [entry["action"] for entry in filtered[:4]] == [
        "report.exported",
        "report.approved",
        "report.edited",
        "report.generated",
    ]
    assert len(filtered) == 4
    assert all(entry["report_id"] == report_id for entry in filtered)
    assert all(isinstance(entry["detail"], dict) for entry in filtered)

    approved = next(entry for entry in filtered if entry["action"] == "report.approved")
    assert approved["actor"] == "陳主任"
    assert approved["detail"] == {"approved_by": "陳主任"}

    # A report filter for a different report excludes this report's entries.
    other = api_client.get("/api/audit-log", params={"report_id": 99999}).json()
    assert other == []


def test_audit_log_validation(demo_client: TestClient) -> None:
    assert demo_client.get("/api/audit-log", params={"limit": "abc"}).status_code == 422
    assert demo_client.get("/api/audit-log", params={"report_id": "abc"}).status_code == 422
