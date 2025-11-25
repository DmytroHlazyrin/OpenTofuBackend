"""OpenTofu HTTP Backend main application."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import (
    Instrumentator as PrometheusFastapiInstrumentator,
)

from app.api.middleware import (
    AuditMiddleware,
    AuthenticationMiddleware,
    PayloadSizeMiddleware,
    RateLimitMiddleware,
    RequestLoggingMiddleware,
)
from app.api.routers import admin, health, lock, state
from app.core.config import settings
from app.core.exceptions import OpenTofuBackendError, StateLockError
from app.core.logging import get_logger, setup_logging
from app.core.observability import instrument_app, setup_tracing

# Setup logging
setup_logging()
logger = get_logger(__name__)

# Setup distributed tracing
setup_tracing(app_name=settings.app_name)


async def cleanup_expired_locks_task() -> None:
    """Background task to cleanup expired locks periodically."""
    from app.infrastructure import db_provider

    cleanup_interval = settings.lock_cleanup_interval_seconds
    logger.info(f"Starting expired locks cleanup task (interval: {cleanup_interval}s)")

    while True:
        try:
            await asyncio.sleep(cleanup_interval)

            # Get lock service with database session
            async with db_provider.get_session() as session:
                from app.services.lock_service import LockService

                lock_service = LockService(session)
                deleted_count = await lock_service.cleanup_expired_locks()

                if deleted_count > 0:
                    logger.info(f"Cleaned up {deleted_count} expired locks")
                else:
                    logger.debug("No expired locks to clean up")

        except asyncio.CancelledError:
            logger.info("Expired locks cleanup task cancelled")
            break
        except Exception as e:
            logger.error(f"Error in expired locks cleanup task: {e}", exc_info=True)
            # Continue running even if one iteration fails
            await asyncio.sleep(60)  # Wait 1 minute before retry


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    from app.infrastructure import cache_provider, db_provider

    logger.info("Starting OpenTofu HTTP Backend...")
    logger.info(f"Storage type: {settings.storage_type}")
    logger.info(f"Auth type: {settings.auth_type}")

    # Initialize infrastructure components
    logger.info("Initializing database connection...")
    db_healthy = await db_provider.health_check()
    if not db_healthy:
        logger.warning("Database health check failed during startup")

    logger.info("Initializing cache connection...")
    cache_healthy = await cache_provider.health_check()
    if not cache_healthy:
        logger.warning("Cache health check failed during startup")

    # Start background tasks
    cleanup_task = asyncio.create_task(cleanup_expired_locks_task())
    logger.info("Background cleanup task started")

    yield

    # Cleanup on shutdown
    logger.info("Shutting down OpenTofu HTTP Backend...")

    # Cancel background tasks
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        logger.info("Background cleanup task stopped")

    await db_provider.close()
    await cache_provider.close()
    logger.info("Cleanup complete")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="HTTP Backend for OpenTofu/Terraform state management",
    lifespan=lifespan,
)

# Setup OpenTelemetry instrumentation for distributed tracing
instrument_app(app)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add custom middleware (order matters - first added is outermost)
# Middleware are executed in REVERSE order of addition (like a stack)
# Last added = first executed (before call_next)
# Correct order of execution:
#   1. RequestLoggingMiddleware (sets request.state.request_id) - must run FIRST
#   2. PayloadSizeMiddleware
#   3. RateLimitMiddleware
#   4. AuthenticationMiddleware (sets request.state.user)
#   5. AuditMiddleware (reads request.state.user and request.state.request_id)
app.add_middleware(AuditMiddleware)  # 5 (last to run)
app.add_middleware(AuthenticationMiddleware)  # 4
app.add_middleware(RateLimitMiddleware)  # 3
app.add_middleware(PayloadSizeMiddleware)  # 2
app.add_middleware(RequestLoggingMiddleware)  # 1 (first to run)

# Setup Prometheus instrumentation
PrometheusFastapiInstrumentator().instrument(app).expose(app)

# Include routers
app.include_router(health.router, tags=["Health"])
app.include_router(state.router, tags=["State"])
app.include_router(lock.router, tags=["Lock"])
app.include_router(admin.router, prefix="/admin", tags=["Admin"])


# Exception handlers
@app.exception_handler(OpenTofuBackendError)
async def opentofu_exception_handler(
    request: Request,
    exc: OpenTofuBackendError,
) -> JSONResponse:
    """Handle OpenTofu backend exceptions."""
    request_id = getattr(request.state, "request_id", "unknown")

    # Special handling for lock errors
    if isinstance(exc, StateLockError):
        content = {
            "error": exc.__class__.__name__,
            "message": exc.message,
            "request_id": request_id,
        }
        if exc.lock_info:
            content["lock_info"] = exc.lock_info

        return JSONResponse(
            status_code=exc.status_code,
            content=content,
        )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.__class__.__name__,
            "message": exc.message,
            "request_id": request_id,
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Handle unexpected exceptions."""
    request_id = getattr(request.state, "request_id", "unknown")
    logger.error(f"Unhandled exception [{request_id}]: {exc}", exc_info=True)

    return JSONResponse(
        status_code=500,
        content={
            "error": "InternalServerError",
            "message": "An unexpected error occurred",
            "request_id": request_id,
        },
    )


@app.get("/")
async def root() -> dict[str, str]:
    """Root endpoint."""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
    }
