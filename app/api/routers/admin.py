"""Admin API endpoints."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import (
    get_backup_service,
    get_state_service,
    require_permission,
)
from app.core.permissions import Permission
from app.models.schemas import StateVersion
from app.services.backup_service import BackupService
from app.services.state_service import StateService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{state_id}/versions")
async def get_state_versions(
    state_id: str,
    request: Request,
    state_service: Annotated[StateService, Depends(get_state_service)],
    _: Annotated[dict, Depends(require_permission(Permission.STATE_READ))],
    limit: int | None = None,
    offset: int = 0,
) -> list[StateVersion]:
    """Get version history for a state.

    **Required Permission:** `state:read`

    Args:
        state_id: Unique state identifier
        request: FastAPI request object
        state_service: State service dependency
        limit: Maximum number of versions to return
        offset: Number of versions to skip

    Returns:
        List of state versions

    Raises:
        StateNotFoundError: If state doesn't exist
    """
    logger.info(f"GET /{state_id}/versions - Request from {request.client.host}")
    versions = await state_service.get_versions(state_id, limit=limit, offset=offset)
    return versions


@router.post("/{state_id}/rollback/{version}", status_code=status.HTTP_200_OK)
async def rollback_state(
    state_id: str,
    version: int,
    request: Request,
    state_service: Annotated[StateService, Depends(get_state_service)],
    _: Annotated[dict, Depends(require_permission(Permission.ADMIN_ROLLBACK))],
) -> dict[str, Any]:
    """Rollback state to a specific version.

    **Required Permission:** `admin:rollback` (Admin only)

    Args:
        state_id: Unique state identifier
        version: Version number to rollback to
        request: FastAPI request object
        state_service: State service dependency

    Returns:
        Rollback confirmation

    Raises:
        StateNotFoundError: If state or version doesn't exist
    """
    logger.info(
        f"POST /{state_id}/rollback/{version} - Request from {request.client.host}"
    )

    # Get user info from request state
    user_info = getattr(request.state, "user", None)
    created_by = None
    if user_info:
        created_by = user_info.get("username") or user_info.get("common_name")

    await state_service.rollback_to_version(
        state_id=state_id,
        version=version,
        created_by=created_by,
    )

    return {
        "message": f"Successfully rolled back state '{state_id}' to version {version}",
        "state_id": state_id,
        "target_version": version,
    }


@router.post("/backup", status_code=status.HTTP_201_CREATED)
async def create_backup(
    request: Request,
    backup_service: Annotated[BackupService, Depends(get_backup_service)],
    _: Annotated[dict, Depends(require_permission(Permission.ADMIN_BACKUP))],
    backup_type: str = "manual",
) -> dict[str, Any]:
    """Create a database backup.

    **Required Permission:** `admin:backup` (Admin only)

    Args:
        request: FastAPI request object
        backup_service: Backup service dependency
        backup_type: Type of backup (manual, scheduled, emergency)

    Returns:
        Backup metadata
    """
    logger.info(f"POST /backup - Request from {request.client.host}")
    backup_metadata = await backup_service.create_backup(backup_type=backup_type)
    return backup_metadata


@router.get("/backups")
async def list_backups(
    request: Request,
    backup_service: Annotated[BackupService, Depends(get_backup_service)],
    _: Annotated[dict, Depends(require_permission(Permission.ADMIN_BACKUP))],
) -> list[dict[str, Any]]:
    """List all available backups.

    **Required Permission:** `admin:backup` (Admin only)

    Args:
        request: FastAPI request object
        backup_service: Backup service dependency

    Returns:
        List of backup metadata
    """
    logger.info(f"GET /backups - Request from {request.client.host}")
    backups = await backup_service.list_backups()
    return backups


@router.post("/restore", status_code=status.HTTP_200_OK)
async def restore_backup(
    backup_key: str,
    request: Request,
    backup_service: Annotated[BackupService, Depends(get_backup_service)],
    _: Annotated[dict, Depends(require_permission(Permission.ADMIN_BACKUP))],
    verify_checksum: bool = True,
) -> dict[str, Any]:
    """Restore database from backup.

    **Required Permission:** `admin:backup` (Admin only)

    Args:
        backup_key: Storage key of backup to restore
        request: FastAPI request object
        backup_service: Backup service dependency
        verify_checksum: Whether to verify backup integrity

    Returns:
        Restore metadata
    """
    logger.info(f"POST /restore - Request from {request.client.host}")
    restore_metadata = await backup_service.restore_backup(
        backup_key=backup_key,
        verify_checksum=verify_checksum,
    )
    return restore_metadata
