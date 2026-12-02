from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT_DIR, get_settings
from .database import Base, engine
from .observability import RequestMetrics, configure_logging, request_id, time_ms
from .routers import (
    auth,
    benchmarks,
    competitors,
    connectors,
    coverage,
    datasets,
    events,
    fusion,
    labs,
    monitoring,
    observations,
    reports,
    research,
    simulation_center,
    stations,
    system,
    workflows,
)
from .seed import seed_database

settings = get_settings()
logger = logging.getLogger("skyquake.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)
    Base.metadata.create_all(bind=engine)
    if settings.auto_seed:
        try:
            seed_database()
        except Exception:
            logger.exception("Database seeding failed; the API will still start with existing data")
    logger.info(
        "SKYQUAKE X API started",
        extra={"event": "startup", "path": settings.database_url},
    )
    yield
    logger.info("SKYQUAKE X API stopped", extra={"event": "shutdown"})


app = FastAPI(
    title="SKYQUAKE X API",
    description=(
        "Scientific multimodal geophysical monitoring and simulation platform. "
        "Real external catalog data and SYNTHETIC generated scenarios are kept explicitly separate. "
        "This is not an operational early-warning service."
    ),
    version=settings.app_version,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.state.metrics = RequestMetrics()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request_id(request)
    request.state.request_id = rid
    started = time_ms()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    except Exception:
        logger.exception(
            "Unhandled request error",
            extra={"request_id": rid, "method": request.method, "path": request.url.path, "status_code": 500},
        )
        raise
    finally:
        duration = time_ms() - started
        client = request.client.host if request.client else "unknown"
        app.state.metrics.record(request.method, request.url.path, status_code, duration)
        logger.info(
            "request",
            extra={
                "request_id": rid,
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "duration_ms": round(duration, 2),
                "client": client,
            },
        )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    response.headers.setdefault("X-Request-ID", getattr(request.state, "request_id", ""))
    return response


API_PREFIX = "/api"
for router in (
    auth.router,
    system.router,
    labs.router,
    events.router,
    stations.router,
    stations.operations,
    observations.router,
    fusion.router,
    connectors.router,
    benchmarks.router,
    monitoring.router,
    workflows.router,
    coverage.router,
    reports.router,
    research.router,
    competitors.router,
    datasets.router,
    simulation_center.router,
):
    app.include_router(router, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}", tags=["system"])
def api_root() -> dict:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/api/docs",
        "health": "/api/system/health",
        "notice": "Real and synthetic data are explicitly separated. Not an operational warning service.",
    }


@app.get("/", include_in_schema=False)
def root() -> dict:
    dist_index = ROOT_DIR / "frontend" / "dist" / "index.html"
    if dist_index.exists():
        from fastapi.responses import FileResponse

        return FileResponse(dist_index)
    return {
        "name": settings.app_name,
        "message": "Frontend development server is separate. Run `npm run dev` in frontend, or build with `npm run build`.",
        "api": "/api",
        "docs": "/api/docs",
    }


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "request_id": getattr(request.state, "request_id", None),
            "message": "The failure was logged. No synthetic data is substituted for an error.",
        },
    )


FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        from fastapi.responses import FileResponse
        from fastapi import HTTPException

        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found")
        if candidate.is_file():
            return FileResponse(candidate)
        index = FRONTEND_DIST / "index.html"
        if index.exists():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Frontend build not found")
