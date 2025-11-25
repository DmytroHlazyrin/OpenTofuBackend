"""FastAPI dependencies for authentication and authorization."""

from collections.abc import AsyncGenerator, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission, UserRole, has_permission
from app.infrastructure import db_provider, storage_provider
from app.services.auth_service import AuthService
from app.services.backup_service import BackupService
from app.services.lock_service import LockService
from app.services.state_service import StateService
from app.services.storage_service import StorageService


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session.

    Yields:
        Database session
    """
    async with db_provider.get_session() as session:
        yield session


async def get_state_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> StateService:
    """Get state service instance.

    Args:
        session: Database session

    Returns:
        StateService instance
    """
    storage_service = StorageService(storage_provider)
    return StateService(session, storage_service)


async def get_lock_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> LockService:
    """Get lock service instance.

    Args:
        session: Database session

    Returns:
        LockService instance
    """
    return LockService(session)


async def get_backup_service(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> BackupService:
    """Get backup service instance.

    Args:
        session: Database session

    Returns:
        BackupService instance
    """
    return BackupService(session, storage_provider)


async def get_auth_service() -> AuthService:
    """Get authentication service instance.

    Yields:
        AuthService instance
    """
    async with db_provider.get_session() as session:
        yield AuthService(session)


def get_current_user(request: Request) -> dict:
    """Get current authenticated user from request state.

    Args:
        request: FastAPI request

    Returns:
        User dict with username and role

    Raises:
        HTTPException: If user is not authenticated
    """
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Basic"},
        )
    return user


def require_role(allowed_roles: list[UserRole]) -> Callable:
    """Dependency to require specific user roles.

    Args:
        allowed_roles: List of allowed roles

    Returns:
        Dependency function that checks user role

    Raises:
        HTTPException: If user doesn't have required role
    """

    def role_checker(current_user: Annotated[dict, Depends(get_current_user)]) -> dict:
        user_role = current_user.get("role")
        if not user_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User role not found",
            )

        try:
            user_role_enum = UserRole(user_role)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Invalid user role: {user_role}",
            ) from None

        if user_role_enum not in allowed_roles:
            required_roles = [r.value for r in allowed_roles]
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required roles: {required_roles}",
            )

        return current_user

    return role_checker


def require_permission(permission: Permission) -> Callable:
    """Dependency to require specific permission.

    Args:
        permission: Required permission

    Returns:
        Dependency function that checks user permission

    Raises:
        HTTPException: If user doesn't have required permission
    """

    def permission_checker(
        current_user: Annotated[dict, Depends(get_current_user)],
    ) -> dict:
        user_role = current_user.get("role")
        if not user_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User role not found",
            )

        try:
            user_role_enum = UserRole(user_role)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Invalid user role: {user_role}",
            ) from None

        if not has_permission(user_role_enum, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Insufficient permissions. Required permission: {permission.value}"
                ),
            )

        return current_user

    return permission_checker


# Convenient pre-configured dependencies
RequireAdmin = Depends(require_role([UserRole.ADMIN]))
RequireUser = Depends(require_role([UserRole.ADMIN, UserRole.USER]))
RequireAnyAuthenticated = Depends(
    require_role([UserRole.ADMIN, UserRole.USER, UserRole.READONLY])
)
