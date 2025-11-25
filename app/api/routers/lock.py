"""Lock API endpoints."""

import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, Response, status
from fastapi.routing import APIRoute

from app.api.dependencies import get_lock_service, require_permission
from app.core.permissions import Permission
from app.models.schemas import LockInfo
from app.services.lock_service import LockService

logger = logging.getLogger(__name__)

router = APIRouter()


def _client_host(request: Request) -> str:
    """Get client host or fallback."""
    return request.client.host if request.client else "unknown"


# Custom route class to support LOCK method
class LockRoute(APIRoute):
    """Custom route that supports LOCK HTTP method."""

    def __init__(self, *args, **kwargs):
        """Initialize with LOCK method support."""
        super().__init__(*args, **kwargs)
        if "LOCK" not in self.methods:
            self.methods.add("LOCK")


# Custom route class to support UNLOCK method
class UnlockRoute(APIRoute):
    """Custom route that supports UNLOCK HTTP method."""

    def __init__(self, *args, **kwargs):
        """Initialize with UNLOCK method support."""
        super().__init__(*args, **kwargs)
        if "UNLOCK" not in self.methods:
            self.methods.add("UNLOCK")


async def _lock_state_handler(
    state_id: str,
    lock_info: LockInfo,
    request: Request,
    lock_service: Annotated[LockService, Depends(get_lock_service)],
    _: Annotated[dict, Depends(require_permission(Permission.STATE_LOCK))],
) -> LockInfo:
    """Lock state for exclusive access.

    Note: This endpoint uses the LOCK HTTP method.
    Documented as POST due to OpenAPI limitations.
    """
    logger.info(
        "LOCK /%s/lock - Request from %s",
        state_id,
        _client_host(request),
    )
    response = await lock_service.acquire_lock(state_id, lock_info)
    return response


async def _unlock_state_handler(
    state_id: str,
    request: Request,
    lock_service: Annotated[LockService, Depends(get_lock_service)],
    _: Annotated[dict, Depends(require_permission(Permission.STATE_LOCK))],
    body: dict = Body(...),
) -> Response:
    """Unlock state.

    **Note:** This endpoint uses the **UNLOCK** HTTP method.
    Documented as POST due to OpenAPI limitations.

    Body should contain: {"ID": "<lock-id>"}
    """
    lock_id = body.get("ID")
    if not lock_id:
        from app.core.exceptions import StateLockError

        raise StateLockError("Missing required field: ID")

    logger.info(
        "UNLOCK /%s/unlock - Request from %s",
        state_id,
        _client_host(request),
    )
    await lock_service.release_lock(state_id, lock_id)
    return Response(status_code=status.HTTP_200_OK)


# LOCK: Real route (Works, but hidden)
router.add_api_route(
    "/{state_id}/lock",
    _lock_state_handler,
    methods=["LOCK"],
    include_in_schema=False,  # Hide to not break OpenAPI validation
)

# LOCK: Route for documentation (Visible as POST)
router.add_api_route(
    "/{state_id}/lock",
    _lock_state_handler,
    methods=["POST"],
    include_in_schema=True,
    name="Lock State (Use HTTP LOCK)",
    description=(
        "**IMPORTANT:** In reality, use the `LOCK` method. "
        "Here it is displayed as `POST` due to Swagger UI limitations."
    ),
    response_model=LockInfo,
)


# UNLOCK: Real route
router.add_api_route(
    "/{state_id}/unlock",
    _unlock_state_handler,
    methods=["UNLOCK"],
    include_in_schema=False,
)

# UNLOCK: Route for documentation
router.add_api_route(
    "/{state_id}/unlock",
    _unlock_state_handler,
    methods=["POST"],
    include_in_schema=True,
    name="Unlock State (Use HTTP UNLOCK)",
    description=(
        "**IMPORTANT:** In reality, use the `UNLOCK` method. "
        "Here it is displayed as `POST` due to Swagger UI limitations."
    ),
)


@router.post("/{state_id}/force-unlock", status_code=status.HTTP_200_OK)
async def force_unlock_state(
    state_id: str,
    request: Request,
    lock_service: Annotated[LockService, Depends(get_lock_service)],
    _: Annotated[
        dict,
        Depends(require_permission(Permission.ADMIN_FORCE_UNLOCK)),
    ],
) -> Response:
    """Force unlock state regardless of lock ID.

    Args:
        state_id: Unique state identifier
        request: FastAPI request object
        lock_service: Lock service dependency

    Returns:
        Empty response with 200 status

    Raises:
        StateLockError: If no lock exists
    """
    logger.info(
        "POST /%s/force-unlock - Request from %s",
        state_id,
        _client_host(request),
    )
    await lock_service.force_unlock(state_id)
    return Response(status_code=status.HTTP_200_OK)
