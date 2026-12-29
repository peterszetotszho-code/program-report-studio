"""Health endpoint and demo/LLM mode selection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app import create_app
from conftest import create_activity


def test_health_demo_mode(demo_client: TestClient) -> None:
    response = demo_client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "demo_mode": True, "llm": "demo"}


def test_health_custom_llm_mode(api_client: TestClient) -> None:
    response = api_client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "demo_mode": False, "llm": "custom"}


def test_env_without_api_key_defaults_to_demo(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("PRS_DEMO_MODE", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    app = create_app(db_path=tmp_path / "env.db")
    with TestClient(app) as client:
        body = client.get("/api/health").json()
    assert body["demo_mode"] is True
    assert body["llm"] == "demo"


def test_env_demo_mode_off_without_key_is_api_mode_and_generate_503(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("PRS_DEMO_MODE", "0")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    app = create_app(db_path=tmp_path / "env.db")
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["demo_mode"] is False
        assert health["llm"] == "deepseek"
        # A non-empty period is needed so generation reaches the LLM check.
        create_activity(client, date="2026-01-15")
        response = client.post(
            "/api/reports/generate",
            json={"from": "2026-01-01", "to": "2026-01-31"},
        )
    assert response.status_code == 503
    assert response.json() == {"detail": "未設定 DEEPSEEK_API_KEY"}
