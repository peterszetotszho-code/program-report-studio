"""Statistics endpoint: hand-calculated aggregates, boundaries, empty periods."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import create_activity


def _seed_three(client: TestClient) -> None:
    create_activity(
        client,
        date="2026-01-15",
        title="長者健康檢查日",
        category="長者服務",
        participants=10,
        volunteers=2,
        volunteer_hours=3.5,
    )
    create_activity(
        client,
        date="2026-01-20",
        title="長者茶藝小組",
        category="長者服務",
        participants=5,
        volunteers=1,
        volunteer_hours=2.25,
    )
    create_activity(
        client,
        date="2026-02-01",
        title="青少年生涯規劃工作坊",
        category="青少年服務",
        participants=7,
        volunteers=3,
        volunteer_hours=4,
    )


def test_stats_summary_hand_calculated(demo_client: TestClient) -> None:
    _seed_three(demo_client)
    response = demo_client.get("/api/stats/summary")
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["period"] == {"from": None, "to": None}
    assert body["totals"] == {
        "activities": 3,
        "attendee_visits": 22,
        "volunteers": 6,
        "volunteer_hours": 9.75,
    }
    # Months ascending.
    assert body["by_month"] == [
        {"month": "2026-01", "activities": 2, "attendee_visits": 15, "volunteer_hours": 5.75},
        {"month": "2026-02", "activities": 1, "attendee_visits": 7, "volunteer_hours": 4.0},
    ]
    # Categories ascending by Unicode string order: 長者服務 before 青少年服務.
    assert body["by_category"] == [
        {"category": "長者服務", "activities": 2, "attendee_visits": 15, "volunteer_hours": 5.75},
        {"category": "青少年服務", "activities": 1, "attendee_visits": 7, "volunteer_hours": 4.0},
    ]


def test_stats_summary_earlier_month_sorted_ascending(demo_client: TestClient) -> None:
    create_activity(demo_client, date="2026-03-10", category="社區教育")
    create_activity(demo_client, date="2026-01-05", category="長者服務")
    create_activity(demo_client, date="2026-02-07", category="家庭服務")
    body = demo_client.get("/api/stats/summary").json()
    assert [row["month"] for row in body["by_month"]] == ["2026-01", "2026-02", "2026-03"]
    assert body["totals"]["activities"] == 3


def test_stats_inclusive_period_boundaries(demo_client: TestClient) -> None:
    _seed_three(demo_client)

    # Both endpoints are included: 2026-01-15 and 2026-01-20 are inside.
    body = demo_client.get(
        "/api/stats/summary", params={"from": "2026-01-15", "to": "2026-01-20"}
    ).json()
    assert body["period"] == {"from": "2026-01-15", "to": "2026-01-20"}
    assert body["totals"] == {
        "activities": 2,
        "attendee_visits": 15,
        "volunteers": 3,
        "volunteer_hours": 5.75,
    }
    assert [row["month"] for row in body["by_month"]] == ["2026-01"]

    single_day = demo_client.get(
        "/api/stats/summary", params={"from": "2026-01-15", "to": "2026-01-15"}
    ).json()
    assert single_day["totals"] == {
        "activities": 1,
        "attendee_visits": 10,
        "volunteers": 2,
        "volunteer_hours": 3.5,
    }

    # A range strictly between activity dates contains nothing.
    inside_gap = demo_client.get(
        "/api/stats/summary", params={"from": "2026-01-16", "to": "2026-01-19"}
    ).json()
    assert inside_gap["totals"]["activities"] == 0


def test_stats_empty_period_returns_coalesced_zeros(demo_client: TestClient) -> None:
    create_activity(demo_client, date="2026-01-15")
    body = demo_client.get(
        "/api/stats/summary", params={"from": "2026-03-01", "to": "2026-03-31"}
    ).json()
    assert body["period"] == {"from": "2026-03-01", "to": "2026-03-31"}
    assert body["totals"] == {
        "activities": 0,
        "attendee_visits": 0,
        "volunteers": 0,
        "volunteer_hours": 0,
    }
    assert body["by_month"] == []
    assert body["by_category"] == []


def test_stats_empty_database_returns_zeros(demo_client: TestClient) -> None:
    body = demo_client.get("/api/stats/summary").json()
    assert body["totals"] == {
        "activities": 0,
        "attendee_visits": 0,
        "volunteers": 0,
        "volunteer_hours": 0,
    }
    assert body["by_month"] == []
    assert body["by_category"] == []


def test_stats_hours_rounded_to_two_decimals(demo_client: TestClient) -> None:
    create_activity(
        demo_client, date="2026-01-05", title="活動一", category="長者服務",
        participants=1, volunteers=1, volunteer_hours=0.1,
    )
    create_activity(
        demo_client, date="2026-01-06", title="活動二", category="長者服務",
        participants=1, volunteers=1, volunteer_hours=0.2,
    )
    body = demo_client.get("/api/stats/summary").json()
    assert body["totals"]["volunteer_hours"] == 0.3
    assert body["by_month"][0]["volunteer_hours"] == 0.3
    assert body["by_category"][0]["volunteer_hours"] == 0.3


@pytest.mark.parametrize("params", [{"from": "2026/01/01"}, {"to": "not-a-date"}])
def test_stats_invalid_date_422(demo_client: TestClient, params: dict) -> None:
    response = demo_client.get("/api/stats/summary", params=params)
    assert response.status_code == 422
    assert response.json()["detail"]
