"""Health check API endpoints."""

import logging

from fastapi import APIRouter, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.core.config import settings
from app.infrastructure import cache_provider, db_provider

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str | dict[str, bool]]:
    """Health check endpoint.

    Returns:
        Health status of the application and its components
    """
    logger.debug("Health check requested")

    db_healthy = await db_provider.health_check()
    cache_healthy = await cache_provider.health_check()

    overall_status = "healthy" if (db_healthy and cache_healthy) else "degraded"

    return {
        "status": overall_status,
        "version": settings.app_version,
        "components": {
            "database": db_healthy,
            "cache": cache_healthy,
        },
    }


@router.get("/ready")
async def readiness_check() -> dict[str, str | bool | dict[str, bool]]:
    """Readiness probe endpoint.

    Returns:
        Readiness status indicating if the application can accept traffic
    """
    logger.debug("Readiness check requested")

    # Check critical components
    db_healthy = await db_provider.health_check()

    is_ready = db_healthy

    return {
        "ready": is_ready,
        "status": "ready" if is_ready else "not-ready",
        "version": settings.app_version,
        "components": {
            "database": db_healthy,
        },
    }


@router.get("/metrics")
async def metrics() -> Response:
    """Prometheus metrics endpoint.

    Returns:
        Prometheus metrics in text format
    """
    logger.debug("Metrics requested")

    # Generate Prometheus metrics
    metrics_data = generate_latest()

    return Response(
        content=metrics_data,
        media_type=CONTENT_TYPE_LATEST,
        status_code=status.HTTP_200_OK,
    )
