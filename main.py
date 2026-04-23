"""
Email Agent Platform — FastAPI Application Entry Point.
"""
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.config import get_settings
from app.db.database import init_db
from app.logging_config import configure_logging

configure_logging()
log = structlog.get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup / shutdown lifecycle."""
    log.info("startup_begin", env=settings.app_env)
    await init_db()
    log.info("database_initialized")
    yield
    log.info("shutdown")


app = FastAPI(
    title="Email Agent Platform",
    description="Multi-agent AI email automation platform powered by LangGraph.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if not settings.is_production else [settings.app_base_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routes ────────────────────────────────────────────────────────────────
app.include_router(api_router)


# ── Health check ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok", "env": settings.app_env}


# ── Serve frontend UI ─────────────────────────────────────────────────────────
try:
    app.mount("/static", StaticFiles(directory="ui"), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_ui():
        return FileResponse("ui/index.html")

except Exception:
    pass  # UI directory may not exist in testing


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)