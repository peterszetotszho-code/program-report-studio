"""Report generation, number checks, editing and the approval gate."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from conftest import (
    STANDARD_TOTALS,
    FakeLLM,
    create_activity,
    four_section_content,
    seed_standard_activities,
)

PERIOD = {"from": "2026-01-01", "to": "2026-01-31"}
DEFAULT_TITLE = "2026-01-01 至 2026-01-31 服務報告"
HEADINGS = ["服務概況", "主要服務內容", "義工參與", "總結與建議"]


def _generate(client: TestClient, **overrides) -> dict:
    payload = {**PERIOD, **overrides}
    response = client.post("/api/reports/generate", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_demo_report_generation_returns_complete_draft(demo_client: TestClient) -> None:
    activities = seed_standard_activities(demo_client)
    report = _generate(demo_client)
    report_id = report["id"]

    assert report["status"] == "draft"
    assert report["version"] == 1
    assert report["title"] == DEFAULT_TITLE
    assert report["period_start"] == "2026-01-01"
    assert report["period_end"] == "2026-01-31"
    assert report["approved_by"] is None
    assert report["approved_at"] is None
    assert report["created_at"].endswith("Z")
    assert report["updated_at"].endswith("Z")

    sections = report["content"]["sections"]
    assert [section["heading"] for section in sections] == HEADINGS
    assert all(section["paragraphs"] for section in sections)
    assert all(
        isinstance(paragraph, str) and paragraph.strip()
        for section in sections
        for paragraph in section["paragraphs"]
    )
    assert report["content"]["cited_record_ids"] == [item["id"] for item in activities]

    # Demo template uses the contract category paragraph format and no new numbers.
    category_lines = sections[1]["paragraphs"]
    assert "長者服務：1 項活動，12 服務人次，義工服務 4 小時。" in category_lines
    assert "青少年服務：1 項活動，8 服務人次，義工服務 2.5 小時。" in category_lines

    assert report["checks"] == {"passed": True, "mismatches": []}

    snapshot = report["data_snapshot"]
    assert snapshot["period"] == {"from": "2026-01-01", "to": "2026-01-31"}
    assert snapshot["stats"]["totals"] == STANDARD_TOTALS
    assert [item["id"] for item in snapshot["activities"]] == [item["id"] for item in activities]
    assert snapshot["generated_at"].endswith("Z")

    # Persisted and retrievable unchanged.
    fetched = demo_client.get(f"/api/reports/{report_id}")
    assert fetched.status_code == 200
    assert fetched.json() == report

    audit = demo_client.get("/api/audit-log", params={"report_id": report_id}).json()
    generated = [entry for entry in audit if entry["action"] == "report.generated"]
    assert len(generated) == 1
    assert generated[0]["actor"] == "staff"
    assert generated[0]["report_id"] == report_id


def test_generate_custom_title_and_actor(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    report = _generate(demo_client, title="自訂服務報告", actor="alice")
    assert report["title"] == "自訂服務報告"

    audit = demo_client.get("/api/audit-log", params={"report_id": report["id"]}).json()
    generated = [entry for entry in audit if entry["action"] == "report.generated"]
    assert len(generated) == 1
    assert generated[0]["actor"] == "alice"


def test_generate_empty_period_422(demo_client: TestClient) -> None:
    create_activity(demo_client, date="2026-01-15")
    response = demo_client.post(
        "/api/reports/generate",
        json={"from": "2026-03-01", "to": "2026-03-31"},
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "此期間沒有活動記錄"}
    assert demo_client.get("/api/reports").json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {"from": "2026-02-01", "to": "2026-01-01"},
        {"from": "2026/01/01", "to": "2026-01-31"},
        {"from": "2026-01-01", "to": "2026-02-30"},
    ],
)
def test_generate_invalid_period_is_rejected(demo_client: TestClient, payload: dict) -> None:
    seed_standard_activities(demo_client)
    response = demo_client.post("/api/reports/generate", json=payload)
    # Contract allows 422 (chosen here) or 400 for invalid date ranges.
    assert response.status_code in {400, 422}
    assert response.json()["detail"]


def test_llm_report_uses_fake_client_and_prompt(demo_client, api_client: TestClient, llm: FakeLLM) -> None:
    activities = seed_standard_activities(api_client)
    llm.content = four_section_content(cited=[item["id"] for item in activities])
    report = _generate(api_client)

    assert report["status"] == "draft"
    assert report["version"] == 1
    assert report["checks"] == {"passed": True, "mismatches": []}
    assert report["content"]["cited_record_ids"] == [item["id"] for item in activities]

    assert len(llm.calls) == 1
    messages = llm.calls[0]
    assert [message["role"] for message in messages] == ["system", "user"]
    prompt = "\n".join(message["content"] for message in messages)
    for heading in HEADINGS:
        assert heading in prompt
    assert "zh-HK" in prompt
    assert "JSON" in prompt
    # The read-only facts (totals and activities) are embedded for the model.
    assert "20" in prompt
    assert "長者健康檢查日" in prompt


def test_llm_report_fences_and_narrative_number_normalisation(api_client: TestClient, llm: FakeLLM) -> None:
    activities = seed_standard_activities(api_client)
    content = four_section_content(cited=[item["id"] for item in activities])
    # 20.0 / 20% normalise to the allowed 20; the Markdown fence must be tolerated.
    content["sections"][0]["paragraphs"] = [
        "本期間共有 2 項活動，服務 20.0 人次，20% 受訪者表示滿意，義工人次為 4，義工服務時數合共 6.5 小時。"
    ]
    llm.content = "```json\n" + json.dumps(content, ensure_ascii=False) + "\n```"
    report = _generate(api_client)
    assert report["checks"] == {"passed": True, "mismatches": []}


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        json.dumps({"sections": []}),
        json.dumps({"sections": [{"heading": "服務概況", "paragraphs": []}]}),
        json.dumps({"sections": [{"heading": "", "paragraphs": ["x"]}]}),
        json.dumps({"sections": [{"heading": "服務概況", "paragraphs": [""]}]}),
    ],
)
def test_llm_invalid_output_returns_502(
    api_client: TestClient, llm: FakeLLM, raw: str
) -> None:
    seed_standard_activities(api_client)
    llm.content = raw
    response = api_client.post("/api/reports/generate", json=PERIOD)
    assert response.status_code == 502
    assert response.json() == {"detail": "AI 回傳格式無效，請重試"}
    assert api_client.get("/api/reports").json() == []


def test_wrong_number_flags_blocks_approval_then_edit_fixes_then_approve(
    api_client: TestClient, llm: FakeLLM
) -> None:
    activities = seed_standard_activities(api_client)
    cited = [item["id"] for item in activities]

    # FakeLLM prose contains one number that is not in the snapshot.
    llm.content = four_section_content(cited=cited, extra_overview="另有 999 人次查詢。")
    report = _generate(api_client)
    report_id = report["id"]
    assert report["checks"] == {
        "passed": False,
        "mismatches": [
            {
                "section_index": 0,
                "paragraph_index": 0,
                "number": "999",
                "message": "數字 999 不在統計資料中",
            }
        ],
    }

    # Approval is blocked while the stored checks fail.
    blocked = api_client.post(
        f"/api/reports/{report_id}/approve", json={"approved_by": "陳主任"}
    )
    assert blocked.status_code == 409
    assert blocked.json() == {"detail": "報告仍有數字與統計不符，請先修正"}
    still_draft = api_client.get(f"/api/reports/{report_id}").json()
    assert still_draft["status"] == "draft"

    # Editing the content recomputes checks against the stored snapshot.
    fixed_content = four_section_content(cited=cited)
    edited = api_client.put(f"/api/reports/{report_id}", json={"content": fixed_content})
    assert edited.status_code == 200, edited.text
    edited_body = edited.json()
    assert edited_body["version"] == 2
    assert edited_body["checks"] == {"passed": True, "mismatches": []}
    assert edited_body["status"] == "draft"

    # Blank approver names are rejected.
    blank = api_client.post(
        f"/api/reports/{report_id}/approve", json={"approved_by": "   "}
    )
    assert blank.status_code == 422
    assert api_client.get(f"/api/reports/{report_id}").json()["status"] == "draft"

    approved = api_client.post(
        f"/api/reports/{report_id}/approve", json={"approved_by": "陳主任"}
    )
    assert approved.status_code == 200, approved.text
    approved_body = approved.json()
    assert approved_body["status"] == "approved"
    assert approved_body["approved_by"] == "陳主任"
    assert approved_body["approved_at"].endswith("Z")
    assert approved_body["version"] == 2

    # Approved reports are immutable.
    edit_after_approval = api_client.put(
        f"/api/reports/{report_id}", json={"content": fixed_content}
    )
    assert edit_after_approval.status_code == 409
    assert edit_after_approval.json() == {"detail": "已批准的報告不可修改"}

    # A second approval is a conflict.
    second = api_client.post(
        f"/api/reports/{report_id}/approve", json={"approved_by": "另一位"}
    )
    assert second.status_code == 409
    assert second.json()["detail"]


def test_wrong_number_with_commas_is_reported_as_written(
    api_client: TestClient, llm: FakeLLM
) -> None:
    seed_standard_activities(api_client)
    llm.content = four_section_content(extra_overview="另有 1,234 人次查詢。")
    report = _generate(api_client)
    assert report["checks"]["passed"] is False
    assert report["checks"]["mismatches"][0]["number"] == "1,234"
    assert report["checks"]["mismatches"][0]["message"] == "數字 1,234 不在統計資料中"


def test_edit_title_recomputes_checks_and_bumps_version(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    report = _generate(demo_client)
    response = demo_client.put(
        f"/api/reports/{report['id']}", json={"title": "修訂標題", "actor": "alice"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "修訂標題"
    assert body["version"] == 2
    assert body["checks"]["passed"] is True

    audit = demo_client.get("/api/audit-log", params={"report_id": report["id"]}).json()
    edited = [entry for entry in audit if entry["action"] == "report.edited"]
    assert len(edited) == 1
    assert edited[0]["actor"] == "alice"


def test_put_report_requires_a_field_and_valid_content(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    report = _generate(demo_client)

    empty_update = demo_client.put(f"/api/reports/{report['id']}", json={"actor": "alice"})
    assert empty_update.status_code == 422

    invalid_content = demo_client.put(
        f"/api/reports/{report['id']}", json={"content": {"sections": []}}
    )
    assert invalid_content.status_code == 422

    unchanged = demo_client.get(f"/api/reports/{report['id']}").json()
    assert unchanged["version"] == 1
    assert unchanged["checks"]["passed"] is True


def test_number_check_uses_stored_snapshot_not_current_database(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    report = _generate(demo_client)
    report_id = report["id"]

    # Insert another activity inside the period after the report was generated.
    create_activity(
        demo_client,
        date="2026-01-25",
        title="報告生成後新增的活動",
        category="長者服務",
        participants=987,
        volunteers=2,
        volunteer_hours=0,
    )

    fetched = demo_client.get(f"/api/reports/{report_id}").json()
    assert len(fetched["data_snapshot"]["activities"]) == 2
    assert fetched["data_snapshot"]["stats"]["totals"] == STANDARD_TOTALS

    # A number that only exists in the new database row is still rejected.
    edited = demo_client.put(
        f"/api/reports/{report_id}",
        json={"content": four_section_content(extra_overview="另有 987 人次查詢。")},
    )
    assert edited.status_code == 200
    body = edited.json()
    assert body["checks"]["passed"] is False
    assert body["checks"]["mismatches"][0]["message"] == "數字 987 不在統計資料中"


def test_list_reports_newest_first_and_includes_checks(demo_client: TestClient) -> None:
    seed_standard_activities(demo_client)
    first = _generate(demo_client)
    second = _generate(demo_client)
    listed = demo_client.get("/api/reports").json()
    assert [item["id"] for item in listed] == [second["id"], first["id"]]
    assert all("checks" in item for item in listed)


def test_missing_report_404s(demo_client: TestClient) -> None:
    assert demo_client.get("/api/reports/999").status_code == 404
    assert demo_client.put("/api/reports/999", json={"title": "x"}).status_code == 404
    assert (
        demo_client.post("/api/reports/999/approve", json={"approved_by": "陳主任"}).status_code
        == 404
    )
