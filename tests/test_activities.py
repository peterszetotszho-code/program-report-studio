"""Activities CRUD, validation, filters and ordering."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import activity, create_activity


def test_create_activity_returns_201_and_public_shape(demo_client: TestClient) -> None:
    payload = activity(notes="備註文字")
    response = demo_client.post("/api/activities", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {
        "id",
        "date",
        "title",
        "category",
        "participants",
        "volunteers",
        "volunteer_hours",
        "notes",
        "import_id",
        "created_at",
    }
    assert body["date"] == payload["date"]
    assert body["title"] == payload["title"]
    assert body["category"] == payload["category"]
    assert body["participants"] == 10
    assert body["volunteers"] == 2
    assert body["volunteer_hours"] == 3.5
    assert body["notes"] == "備註文字"
    assert body["import_id"] is None
    assert body["created_at"].endswith("Z")


def test_create_activity_notes_is_optional(demo_client: TestClient) -> None:
    payload = activity()
    payload.pop("notes")
    response = demo_client.post("/api/activities", json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["notes"] == ""


@pytest.mark.parametrize(
    "overrides",
    [
        {"date": "2026/01/15"},
        {"date": "2026-13-01"},
        {"title": ""},
        {"title": "   "},
        {"category": ""},
        {"participants": -1},
        {"participants": 1.5},
        {"participants": "abc"},
        {"volunteers": -1},
        {"volunteers": 1.5},
        {"volunteers": 0, "volunteer_hours": 1.0},
        {"volunteer_hours": -0.5},
        {"volunteer_hours": "abc"},
    ],
)
def test_create_activity_rejects_invalid_fields(
    demo_client: TestClient, overrides: dict
) -> None:
    response = demo_client.post("/api/activities", json=activity(**overrides))
    assert response.status_code == 422
    assert demo_client.get("/api/activities").json() == []


def test_update_activity(demo_client: TestClient) -> None:
    created = create_activity(demo_client)
    updated_payload = activity(
        date="2026-02-01",
        title="更新的活動",
        category="家庭服務",
        participants=30,
        volunteers=5,
        volunteer_hours=7.25,
        notes="更新備註",
    )
    response = demo_client.put(f"/api/activities/{created['id']}", json=updated_payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == created["id"]
    assert body["date"] == "2026-02-01"
    assert body["title"] == "更新的活動"
    assert body["category"] == "家庭服務"
    assert body["participants"] == 30
    assert body["volunteers"] == 5
    assert body["volunteer_hours"] == 7.25
    assert body["notes"] == "更新備註"

    listed = demo_client.get("/api/activities").json()
    assert len(listed) == 1
    assert listed[0]["title"] == "更新的活動"


def test_update_activity_validation_422(demo_client: TestClient) -> None:
    created = create_activity(demo_client)
    response = demo_client.put(
        f"/api/activities/{created['id']}",
        json=activity(volunteers=0, volunteer_hours=2.0),
    )
    assert response.status_code == 422


def test_delete_activity_204_and_missing_404(demo_client: TestClient) -> None:
    created = create_activity(demo_client)
    response = demo_client.delete(f"/api/activities/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert demo_client.get("/api/activities").json() == []

    missing = demo_client.delete(f"/api/activities/{created['id']}")
    assert missing.status_code == 404
    assert missing.json()["detail"]


def test_update_and_delete_missing_activity_404(demo_client: TestClient) -> None:
    put_response = demo_client.put("/api/activities/999", json=activity())
    assert put_response.status_code == 404
    assert put_response.json()["detail"]

    delete_response = demo_client.delete("/api/activities/999")
    assert delete_response.status_code == 404
    assert delete_response.json()["detail"]


def _seed_for_filters(client: TestClient) -> None:
    create_activity(client, date="2026-01-10", title="A", category="長者服務")
    create_activity(client, date="2026-01-20", title="B", category="青少年服務")
    create_activity(client, date="2026-02-05", title="C", category="長者服務")
    create_activity(client, date="2026-01-20", title="D", category="長者服務")


def test_list_activities_ordered_date_desc_then_id_desc(demo_client: TestClient) -> None:
    _seed_for_filters(demo_client)
    titles = [item["title"] for item in demo_client.get("/api/activities").json()]
    # Same date (2026-01-20): the later-created D comes before B.
    assert titles == ["C", "D", "B", "A"]


def test_list_activities_inclusive_date_filters(demo_client: TestClient) -> None:
    _seed_for_filters(demo_client)

    same_day = demo_client.get(
        "/api/activities", params={"from": "2026-01-20", "to": "2026-01-20"}
    ).json()
    assert [item["title"] for item in same_day] == ["D", "B"]

    up_to = demo_client.get("/api/activities", params={"to": "2026-01-20"}).json()
    assert [item["title"] for item in up_to] == ["D", "B", "A"]

    from_date = demo_client.get("/api/activities", params={"from": "2026-01-20"}).json()
    assert [item["title"] for item in from_date] == ["C", "D", "B"]

    outside = demo_client.get(
        "/api/activities", params={"from": "2026-01-21", "to": "2026-01-31"}
    ).json()
    assert outside == []


def test_list_activities_category_filter(demo_client: TestClient) -> None:
    _seed_for_filters(demo_client)
    filtered = demo_client.get("/api/activities", params={"category": "長者服務"}).json()
    assert [item["title"] for item in filtered] == ["C", "D", "A"]

    combined = demo_client.get(
        "/api/activities",
        params={"from": "2026-01-01", "to": "2026-01-31", "category": "長者服務"},
    ).json()
    assert [item["title"] for item in combined] == ["D", "A"]

    none = demo_client.get("/api/activities", params={"category": "不存在"}).json()
    assert none == []


@pytest.mark.parametrize("bad_date", ["2026/01/01", "2026-13-01", "not-a-date"])
def test_list_activities_invalid_date_422(demo_client: TestClient, bad_date: str) -> None:
    response = demo_client.get("/api/activities", params={"from": bad_date})
    assert response.status_code == 422
    assert response.json()["detail"]


def test_list_activities_invalid_to_date_422(demo_client: TestClient) -> None:
    response = demo_client.get("/api/activities", params={"to": "2026-02-30"})
    assert response.status_code == 422
