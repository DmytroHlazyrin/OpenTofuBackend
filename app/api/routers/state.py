"""State API endpoints."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.dependencies import (
    get_lock_service,
    get_state_service,
    require_permission,
)
from app.core.exceptions import StateLockError
from app.core.permissions import Permission
from app.services.lock_service import LockService
from app.services.state_service import StateService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{state_id}")
async def get_state(
    state_id: str,
    request: Request,
    state_service: Annotated[StateService, Depends(get_state_service)],
    _: Annotated[dict, Depends(require_permission(Permission.STATE_READ))],
) -> dict[str, Any]:
    """Get current state.

    **Required Permission:** `state:read`

    Args:
        state_id: Unique state identifier
        request: FastAPI request object
        state_service: State service dependency

    Returns:
        State content as JSON

    Raises:
        StateNotFoundError: If state doesn't exist
    """
    logger.info(f"GET /{state_id} - Request from {request.client.host}")
    content = await state_service.get_state(state_id)
    return content


@router.post("/{state_id}", status_code=status.HTTP_200_OK)
@router.put("/{state_id}", status_code=status.HTTP_200_OK)
async def create_or_update_state(
    state_id: str,
    content: dict[str, Any],
    request: Request,
    state_service: Annotated[StateService, Depends(get_state_service)],
    lock_service: Annotated[LockService, Depends(get_lock_service)],
    _: Annotated[dict, Depends(require_permission(Permission.STATE_WRITE))],
    ID: str | None = Query(None, description="Lock ID for verification"),
) -> Response:
    """Create or update state.

    Args:
        state_id: Unique state identifier
        content: State content as JSON
        request: FastAPI request object
        state_service: State service dependency
        lock_service: Lock service dependency
        ID: Optional lock ID from query parameter (OpenTofu uses 'ID' as param name)

    Returns:
        Empty response with 200 status

    Raises:
        ValidationError: If content is invalid
        StateLockError: If state is locked or lock ID doesn't match
    """
    logger.info(f"POST/PUT /{state_id} - Request from {request.client.host}")

    # Check if state exists
    exists = await state_service.state_exists(state_id)

    # Get user info from request state (set by auth middleware)
    user_info = getattr(request.state, "user", None)
    created_by = None
    if user_info:
        created_by = user_info.get("username") or user_info.get("common_name")

    # Check if state is locked (critical for OpenTofu spec compliance)
    lock_info = await lock_service.get_lock_info(state_id)

    if lock_info:
        if not ID:
            logger.warning(f"State {state_id} is locked but no lock ID provided")
            raise StateLockError(
                f"State '{state_id}' is locked. "
                f"Lock ID must be provided as query parameter ?ID=<lock-id>",
                lock_info={
                    "ID": lock_info.ID,
                    "Operation": lock_info.Operation,
                    "Info": lock_info.Info,
                    "Who": lock_info.Who,
                    "Version": lock_info.Version,
                    "Created": lock_info.Created.isoformat(),
                    "Path": lock_info.Path,
                },
            )

        if lock_info.ID != ID:
            logger.warning(
                f"Lock ID mismatch for state {state_id}: "
                f"expected {lock_info.ID}, got {ID}"
            )
            raise StateLockError(
                f"Lock ID mismatch for state '{state_id}': cannot update state",
                lock_info={
                    "ID": lock_info.ID,
                    "Operation": lock_info.Operation,
                    "Info": lock_info.Info,
                    "Who": lock_info.Who,
                    "Version": lock_info.Version,
                    "Created": lock_info.Created.isoformat(),
                    "Path": lock_info.Path,
                },
            )

        # Lock ID matches - allow update
        logger.info(f"Lock ID verified for state {state_id}")

    if exists:
        # Update existing state
        await state_service.update_state(
            state_id=state_id,
            content=content,
            lock_id=ID,
            created_by=created_by,
        )
    else:
        # Create new state
        await state_service.create_state(
            state_id=state_id,
            content=content,
            created_by=created_by,
        )

    return Response(status_code=status.HTTP_200_OK)


@router.delete("/{state_id}", status_code=status.HTTP_200_OK)
async def delete_state(
    state_id: str,
    request: Request,
    state_service: Annotated[StateService, Depends(get_state_service)],
    _: Annotated[dict, Depends(require_permission(Permission.STATE_DELETE))],
) -> Response:
    """Delete state.

    Args:
        state_id: Unique state identifier
        request: FastAPI request object
        state_service: State service dependency

    Returns:
        Empty response with 200 status

    Raises:
        StateNotFoundError: If state doesn't exist
    """
    logger.info(f"DELETE /{state_id} - Request from {request.client.host}")
    await state_service.delete_state(state_id)
    return Response(status_code=status.HTTP_200_OK)
