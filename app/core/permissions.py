"""Permission system for RBAC."""

from enum import Enum


class Permission(str, Enum):
    """Available permissions in the system."""

    # State operations
    STATE_READ = "state:read"
    STATE_WRITE = "state:write"
    STATE_DELETE = "state:delete"
    STATE_LOCK = "state:lock"

    # Admin operations
    ADMIN_BACKUP = "admin:backup"
    ADMIN_ROLLBACK = "admin:rollback"
    ADMIN_FORCE_UNLOCK = "admin:force_unlock"


class UserRole(str, Enum):
    """User roles in the system."""

    ADMIN = "admin"
    USER = "user"
    READONLY = "readonly"


# Role to Permissions mapping
ROLE_PERMISSIONS: dict[UserRole, list[Permission]] = {
    UserRole.ADMIN: [
        Permission.STATE_READ,
        Permission.STATE_WRITE,
        Permission.STATE_DELETE,
        Permission.STATE_LOCK,
        Permission.ADMIN_BACKUP,
        Permission.ADMIN_ROLLBACK,
        Permission.ADMIN_FORCE_UNLOCK,
    ],
    UserRole.USER: [
        Permission.STATE_READ,
        Permission.STATE_WRITE,
        Permission.STATE_DELETE,
        Permission.STATE_LOCK,
    ],
    UserRole.READONLY: [
        Permission.STATE_READ,
    ],
}


def has_permission(role: UserRole, permission: Permission) -> bool:
    """Check if a role has a specific permission.

    Args:
        role: User role to check
        permission: Permission to verify

    Returns:
        True if role has the permission, False otherwise
    """
    return permission in ROLE_PERMISSIONS.get(role, [])


def get_role_permissions(role: UserRole) -> list[Permission]:
    """Get all permissions for a given role.

    Args:
        role: User role

    Returns:
        List of permissions for the role
    """
    return ROLE_PERMISSIONS.get(role, [])
