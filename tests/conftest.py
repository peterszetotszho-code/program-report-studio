"""Shared fixtures and black-box helpers for the Program Report Studio tests.

Tests only talk to the app through its public HTTP API and the documented
``create_app`` factory. No test requires network access or a real API key.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import create_app  # noqa: E402

HEADERS = ["日期", "活動名稱", "類別", "參加人數", "義工人數", "義工時數", "備註"]
SAMPLE_CSV = REPO_ROOT / "sample_data" / "activities_sample.csv"
ERRORS_CSV = REPO_ROOT / "sample_data" / "activities_with_errors.csv"

# Totals produced by ``seed_standard_activities``; also the default
# ``four_section_content`` numbers so fake-LLM prose passes the number check.
STANDARD_TOTALS = {
    "activities": 2,
    "attendee_visits": 20,
    "volunteers": 4,
    "volunteer_hours": 6.5,
}


def csv_bytes(
    rows: list[list[Any]] | list[tuple[Any, ...]],
    headers: list[str] | None = None,
    encoding: str = "utf-8-sig",
) -> bytes:
    """Serialise rows to CSV bytes with the contract headers by default."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers if headers is not None else HEADERS)
    writer.writerows(rows)
    return buffer.getvalue().encode(encoding)


def activity(**overrides: Any) -> dict[str, Any]:
    """A valid activity payload, with optional field overrides."""
    payload: dict[str, Any] = {
        "date": "2026-01-15",
        "title": "長者健康檢查日",
        "category": "長者服務",
        "participants": 10,
        "volunteers": 2,
        "volunteer_hours": 3.5,
        "notes": "",
    }
    payload.update(overrides)
    return payload


def create_activity(client: TestClient, **overrides: Any) -> dict[str, Any]:
    """POST an activity and return the created object, asserting 201."""
    response = client.post("/api/activities", json=activity(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def seed_standard_activities(client: TestClient) -> list[dict[str, Any]]:
    """Insert two activities whose totals equal ``STANDARD_TOTALS``."""
    first = create_activity(
        client,
        date="2026-01-15",
        title="長者健康檢查日",
        category="長者服務",
        participants=12,
        volunteers=2,
        volunteer_hours=4,
        notes="",
    )
    second = create_activity(
        client,
        date="2026-01-20",
        title="青少年生涯規劃工作坊",
        category="青少年服務",
        participants=8,
        volunteers=2,
        volunteer_hours=2.5,
        notes="",
    )
    return [first, second]


def _format_hours(value: float | int) -> str:
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def four_section_content(
    totals: dict[str, Any] | None = None,
    cited: list[int] | None = None,
    extra_overview: str = "",
) -> dict[str, Any]:
    """Build a valid four-section LLM payload that only cites snapshot numbers."""
    merged = {**STANDARD_TOTALS, **(totals or {})}
    hours = _format_hours(merged["volunteer_hours"])
    overview = (
        f"本期間共有 {merged['activities']} 項活動，服務 {merged['attendee_visits']} 人次，"
        f"義工人次為 {merged['volunteers']}，義工服務時數合共 {hours} 小時。"
        f"{extra_overview}"
    )
    return {
        "sections": [
            {"heading": "服務概況", "paragraphs": [overview]},
            {
                "heading": "主要服務內容",
                "paragraphs": ["中心提供長者服務及青少年服務，活動內容多元。"],
            },
            {"heading": "義工參與", "paragraphs": [f"期內義工人次為 {merged['volunteers']}。"]},
            {
                "heading": "總結與建議",
                "paragraphs": ["建議繼續善用義工力量，按實際需要調整活動安排。"],
            },
        ],
        "cited_record_ids": list(cited or []),
    }


class FakeLLM:
    """Deterministic stand-in for the LLM client interface (``complete(messages)``)."""

    def __init__(self, content: Any | None = None) -> None:
        # ``content`` may be a dict (JSON-encoded on return) or a raw string.
        self.content = content if content is not None else four_section_content()
        self.calls: list[list[dict[str, Any]]] = []

    def complete(self, messages: list[dict[str, Any]]) -> str:
        self.calls.append(messages)
        if isinstance(self.content, str):
            return self.content
        return json.dumps(self.content, ensure_ascii=False)


@pytest.fixture
def demo_client(tmp_path: Path) -> TestClient:
    """Test client running in the deterministic demo mode."""
    app = create_app(db_path=tmp_path / "demo.db", demo_mode=True)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def llm() -> FakeLLM:
    """A shared FakeLLM instance injected into ``api_client``."""
    return FakeLLM()


@pytest.fixture
def api_client(tmp_path: Path, llm: FakeLLM) -> TestClient:
    """Test client in API mode backed by the deterministic FakeLLM."""
    app = create_app(db_path=tmp_path / "api.db", llm_client=llm, demo_mode=False)
    with TestClient(app) as client:
        yield client
