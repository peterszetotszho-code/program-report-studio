"""Program Report Studio backend application factory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import load_settings
from .db import init_db
from .routes import activities, audit, health, imports, reports, stats

__all__ = ["create_app"]


def create_app(
    db_path: str | Path | None = None,
    llm_client: Any | None = None,
    demo_mode: bool | None = None,
) -> FastAPI:
    """Build the FastAPI app, initialising the SQLite schema.

    Args:
        db_path: SQLite file path; defaults to ``PRS_DB_PATH`` or ``<repo>/data/program-report-studio.db``.
        llm_client: Object with ``complete(messages) -> str``; used unless demo mode is on.
        demo_mode: Force demo (``True``) or API mode (``False``); ``None`` uses env rules.
    """
    settings = load_settings(db_path=db_path, llm_client=llm_client, demo_mode=demo_mode)
    init_db(settings.db_path)

    app = FastAPI(title="Program Report Studio API", version="1.0.0")
    app.state.settings = settings
    app.state.llm_client = llm_client

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for module in (health, imports, activities, stats, reports, audit):
        app.include_router(module.router)

    if settings.sample_data_dir.is_dir():
        app.mount(
            "/sample-data",
            StaticFiles(directory=str(settings.sample_data_dir)),
            name="sample-data",
        )

    dist = settings.frontend_dist
    if dist.is_dir():
        assets = dist / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="frontend-assets")

        index_file = dist / "index.html"
        dist_root = dist.resolve()

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str) -> FileResponse:
            """Serve built frontend files, falling back to index.html for SPA routes."""
            first_segment = full_path.split("/", 1)[0]
            if first_segment in {"api", "sample-data"}:
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (dist / full_path).resolve()
            if full_path and candidate.is_file() and dist_root in candidate.parents:
                return FileResponse(candidate)
            if index_file.is_file():
                return FileResponse(index_file)
            raise HTTPException(status_code=404, detail="Not Found")

    return app
