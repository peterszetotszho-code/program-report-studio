"""Application settings resolved from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@dataclass(frozen=True)
class Settings:
    """Immutable runtime configuration for one app instance."""

    repo_root: Path
    db_path: Path
    demo_mode: bool
    llm_mode: str
    deepseek_api_key: str | None
    deepseek_model: str
    deepseek_base_url: str
    cors_origins: list[str]

    @property
    def frontend_dist(self) -> Path:
        return self.repo_root / "frontend" / "dist"

    @property
    def sample_data_dir(self) -> Path:
        return self.repo_root / "sample_data"


def _parse_demo_flag(raw: str) -> bool | None:
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return None


def load_settings(
    db_path: str | Path | None = None,
    llm_client: Any | None = None,
    demo_mode: bool | None = None,
) -> Settings:
    """Build settings from env vars plus explicit ``create_app`` overrides.

    Demo-mode resolution order: explicit argument, ``PRS_DEMO_MODE`` env var,
    an injected ``llm_client`` (API mode), then presence of ``DEEPSEEK_API_KEY``.
    """
    repo_root = Path(__file__).resolve().parents[2]

    if db_path is None:
        env_db = os.environ.get("PRS_DB_PATH", "").strip()
        resolved_db = Path(env_db) if env_db else repo_root / "data" / "program-report-studio.db"
    else:
        resolved_db = Path(db_path)

    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip() or None
    env_demo = _parse_demo_flag(os.environ.get("PRS_DEMO_MODE", ""))

    if demo_mode is not None:
        demo = bool(demo_mode)
    elif env_demo is not None:
        demo = env_demo
    elif llm_client is not None:
        # An injected client (used by tests) is an explicit API-mode signal.
        demo = False
    else:
        demo = api_key is None

    if demo:
        llm_mode = "demo"
    elif llm_client is not None:
        llm_mode = "custom"
    else:
        llm_mode = "deepseek"

    raw_origins = os.environ.get("PRS_CORS_ORIGINS", "").strip()
    if raw_origins:
        origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    else:
        origins = list(DEFAULT_CORS_ORIGINS)

    return Settings(
        repo_root=repo_root,
        db_path=resolved_db,
        demo_mode=demo,
        llm_mode=llm_mode,
        deepseek_api_key=api_key,
        deepseek_model=os.environ.get("DEEPSEEK_MODEL", "").strip() or "deepseek-chat",
        deepseek_base_url=os.environ.get("DEEPSEEK_BASE_URL", "").strip() or "https://api.deepseek.com",
        cors_origins=origins,
    )
