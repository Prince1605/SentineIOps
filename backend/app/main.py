from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .config import Settings
from .database.db import Database
from .services.investigation_service import InvestigationService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="SentinelOps", version="1.0.0", description="Autonomous AI-powered production incident investigator")
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])
    app.state.service = InvestigationService(settings, Database(settings.db_path))
    app.include_router(router)
    dist = settings.frontend_dist
    if (dist / "index.html").exists():  # single-process deployment: serve the built React app
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (dist / path).resolve()
            return FileResponse(f if f.is_file() and dist.resolve() in f.parents else dist / "index.html")
    return app


app = create_app()
