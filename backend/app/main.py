"""FastAPI application entrypoint with CORS, iframe security headers, health, and SPA support."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.v1.routes import router as v1_router
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.engine.retention import purge_expired_photos
from app.services.demo_seed import seed_demo_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db()
    with SessionLocal() as db:
        seed_demo_data(db, settings)
        purge_expired_photos(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AttendanceGuard API",
        version="2.0.0",
        description=(
            "Classroom attendance verification, CCTV capture, and facial recognition "
            "assistant for Newton School of Technology."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{settings.api_prefix}/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def portal_frame_headers(request: Request, call_next):
        response = await call_next(request)
        if settings.allowed_frame_ancestors:
            response.headers["Content-Security-Policy"] = (
                f"frame-ancestors {settings.allowed_frame_ancestors};"
            )
        return response

    @app.get("/health", tags=["health"])
    def health_check() -> Dict[str, str]:
        db_status = "ok"
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"
        return {
            "status": "ok" if db_status == "ok" else "degraded",
            "app": settings.app_name,
            "database": db_status,
            "kent_adapter": settings.kent_adapter,
            "auth_provider": settings.auth_provider,
            "demo_mode": str(settings.demo_mode).lower(),
        }

    app.include_router(v1_router, prefix=settings.api_prefix)

    dist_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/attendanceguard-upload.js", include_in_schema=False)
        @app.get("/proxyguard-upload.js", include_in_schema=False)
        def serve_web_component():
            for fname in ("attendanceguard-upload.js", "proxyguard-upload.js"):
                wc_path = dist_dir / fname
                if wc_path.exists():
                    return FileResponse(wc_path, media_type="application/javascript")
            raise HTTPException(status_code=404, detail="Web component bundle not found")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path in {"docs", "redoc", "health"}:
                raise HTTPException(status_code=404, detail="Not found")
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
