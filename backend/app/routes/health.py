"""Health endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def get_health(request: Request) -> dict:
    """Report liveness plus the active demo/LLM mode."""
    settings = request.app.state.settings
    return {"status": "ok", "demo_mode": settings.demo_mode, "llm": settings.llm_mode}
