"""
FastAPI Application Entry Point for ICC XML v1.0 to v2.0 Conversion Service

This module initializes the FastAPI application with:
- CORS middleware for frontend integration
- API routers for conversion and health check endpoints
- Startup/shutdown lifecycle events
- Global exception handlers
"""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, text

from app.api.endpoints import conversion, health, cache, activity
from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.logging import setup_logging, get_logger
from app.db.session import engine
from app.db.base import Base
import app.db.models  # noqa: F401 — ensure all models are registered

# Setup logging
setup_logging()
logger = get_logger(__name__)


async def _stuck_job_checker() -> None:
    """Background task: every 60 s, auto-fail PROCESSING jobs with no DB update for 15+ min."""
    from app.db.session import AsyncSessionLocal
    from app.db.models import JobStatus
    from app.services.job_manager import job_manager

    while True:
        await asyncio.sleep(60)
        try:
            async with AsyncSessionLocal() as db:
                stuck = await job_manager.get_stuck_processing_jobs(db, threshold_minutes=15)
            for job in stuck:
                stage_name = job.current_stage or "unknown"
                async with AsyncSessionLocal() as db:
                    await job_manager.update_job_status(
                        db, job.job_id, JobStatus.FAILED,
                        error_message=(
                            f"Job timed out — no progress detected for 15+ minutes "
                            f"at '{stage_name}' stage. The job may have crashed silently."
                        ),
                    )
                logger.warning(f"[{job.job_id}] Auto-failed stuck job at {stage_name}")
        except Exception as exc:
            logger.error(f"Stuck job checker error: {exc}", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifecycle manager for FastAPI application.

    Handles startup and shutdown events:
    - Creates necessary directories on startup
    - Ensures DB tables exist (idempotent, safe for first run)
    - Disposes DB engine on shutdown
    """
    logger.info("Starting ICC XML Conversion Service...")

    # ------------------------------------------------------------------
    # Production safety: never start with placeholder credentials.
    # In dev these defaults are fine; in production they would allow JWT
    # forgery and trivial admin login.
    # ------------------------------------------------------------------
    if settings.is_production:
        _insecure_defaults = []
        if "change-me" in settings.jwt_secret_key.lower():
            _insecure_defaults.append("JWT_SECRET_KEY")
        if settings.admin_password in ("admin123", "admin", "password"):
            _insecure_defaults.append("ADMIN_PASSWORD")
        if _insecure_defaults:
            msg = (
                "Refusing to start in production with default secrets: "
                + ", ".join(_insecure_defaults)
                + ". Set them via environment variables."
            )
            logger.critical(msg)
            raise RuntimeError(msg)

    # Ensure required directories exist
    for directory in [settings.uploads_dir, settings.outputs_dir, settings.logs_dir]:
        Path(directory).mkdir(parents=True, exist_ok=True)

    # Create DB tables if they don't exist yet (Alembic handles schema changes;
    # this handles the very first cold start before alembic upgrade head runs)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Inline migrations — these are forward-compatible idempotent statements.
    # ALTER TABLE ADD COLUMN will fail on SQLite if the column already exists;
    # that is the ONLY exception we should swallow. Everything else is a real
    # DDL problem and must surface so we don't ship with a half-migrated schema.
    from sqlalchemy.exc import OperationalError, ProgrammingError

    async with engine.begin() as conn:
        for ddl in [
            "ALTER TABLE jobs ADD COLUMN deleted_at DATETIME",
            "ALTER TABLE jobs ADD COLUMN user_id INTEGER REFERENCES users(id)",
            "ALTER TABLE users ADD COLUMN spend_limit_usd REAL",
            # job_files table for S3 file tracking
            """CREATE TABLE IF NOT EXISTS job_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id VARCHAR(64) REFERENCES jobs(job_id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id),
                file_type VARCHAR(16) NOT NULL,
                original_filename VARCHAR(512) NOT NULL,
                content_type VARCHAR(128) NOT NULL DEFAULT 'application/xml',
                file_size_bytes BIGINT,
                s3_key VARCHAR(1024),
                s3_bucket VARCHAR(256),
                local_path VARCHAR(1024),
                uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                expires_at DATETIME
            )""",
            "CREATE INDEX IF NOT EXISTS ix_job_files_job_type ON job_files(job_id, file_type)",
            "CREATE INDEX IF NOT EXISTS ix_job_files_user ON job_files(user_id)",
        ]:
            try:
                await conn.execute(text(ddl))
            except (OperationalError, ProgrammingError) as exc:
                msg = str(exc).lower()
                # Expected: column/table already exists. SQLite says
                # "duplicate column name"; Postgres says "already exists".
                if "duplicate column" in msg or "already exists" in msg:
                    continue
                logger.error(f"Inline migration failed for DDL: {ddl[:80]!r} — {exc}")
                raise

    # Seed default super admin user if no users exist
    from app.db.session import AsyncSessionLocal
    from app.db.models import User, UserRole
    from app.auth.utils import hash_password
    from sqlalchemy import select as sa_select
    async with AsyncSessionLocal() as db:
        count = await db.scalar(sa_select(func.count()).select_from(User))
        if not count:
            admin = User(
                username=settings.admin_username,
                hashed_password=hash_password(settings.admin_password),
                role=UserRole.SUPER_ADMIN,
                is_active=True,
            )
            db.add(admin)
            await db.commit()
            logger.info(f"Created default super admin user: {settings.admin_username}")

    # One-time migration: promote root ADMIN accounts (no creator) to SUPER_ADMIN.
    # SQLAlchemy stores enum names in uppercase (e.g. 'ADMIN', 'SUPER_ADMIN').
    async with AsyncSessionLocal() as db:
        await db.execute(
            text("UPDATE users SET role = 'SUPER_ADMIN' WHERE role = 'ADMIN' AND created_by_id IS NULL"),
        )
        await db.commit()

    # Assign any legacy jobs (created before auth) to the first super admin
    async with AsyncSessionLocal() as db:
        first_admin = await db.scalar(
            sa_select(User).where(User.role == UserRole.SUPER_ADMIN).order_by(User.id)
        )
        if first_admin:
            await db.execute(
                text("UPDATE jobs SET user_id = :admin_id WHERE user_id IS NULL"),
                {"admin_id": first_admin.id},
            )
            await db.commit()

    logger.info("Service started successfully")

    # Start background tasks
    checker_task = asyncio.create_task(_stuck_job_checker())

    yield

    # Shutdown: cancel background tasks then release DB connection pool.
    # Stop the conversion queue worker FIRST so any in-flight job can record
    # its INTERRUPTED status before the engine pool closes.
    try:
        await conversion.shutdown_queue_worker()
    except Exception as exc:
        logger.warning(f"Queue worker shutdown raised: {exc}")

    checker_task.cancel()
    try:
        await checker_task
    except asyncio.CancelledError:
        pass
    await engine.dispose()
    logger.info("Shutting down ICC XML Conversion Service...")


# Create FastAPI application
app = FastAPI(
    title="ICC XML Conversion API",
    description="Convert ICC XML v1.0 documents to v2.0 format using AI-powered classification",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth_router, prefix="/api", tags=["Auth"])
app.include_router(health.router,      prefix="/api", tags=["Health"])
app.include_router(conversion.router,  prefix="/api", tags=["Conversion"])
app.include_router(cache.router,       prefix="/api", tags=["Cache Management"])
app.include_router(activity.router,    prefix="/api", tags=["Activity"])


@app.get("/")
async def root():
    """Root endpoint with service information."""
    return {
        "service": "ICC XML Conversion API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler for unhandled errors."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.debug else "An unexpected error occurred",
        },
    )


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
