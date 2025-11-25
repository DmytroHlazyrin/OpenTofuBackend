# Role-Based Access Control (RBAC)

## Overview

OpenTofu Backend implements RBAC to control API endpoint access. Each user has a role that defines their permissions.

## Roles

### 1. **Admin** (`admin`)

Full access to all operations, including administrative commands.

**Permissions:**
- `state:read` - Read state files
- `state:write` - Create/update states
- `state:delete` - Delete states
- `state:lock` - Lock/unlock states
- `state:unlock` - Unlock states
- `admin:backup` - Create and restore backups
- `admin:rollback` - Rollback to previous versions
- `admin:force_unlock` - Force unlock states
- `admin:user_manage` - Manage users

### 2. **User** (`user`)

Standard user for OpenTofu/Terraform operations.

**Permissions:**
- `state:read` - Read state files
- `state:write` - Create/update states
- `state:delete` - Delete states
- `state:lock` - Lock states
- `state:unlock` - Unlock states

### 3. **Readonly** (`readonly`)

Read-only access for monitoring and audit purposes.

**Permissions:**
- `state:read` - Read state files

## Access Matrix

| Endpoint | Method | Admin | User | Readonly |
|----------|--------|-------|------|----------|
| `GET /{state_id}` | GET | ✅ | ✅ | ✅ |
| `POST/PUT /{state_id}` | POST/PUT | ✅ | ✅ | ❌ |
| `DELETE /{state_id}` | DELETE | ✅ | ✅ | ❌ |
| `LOCK /{state_id}/lock` | LOCK | ✅ | ✅ | ❌ |
| `UNLOCK /{state_id}/unlock` | UNLOCK | ✅ | ✅ | ❌ |
| `POST /{state_id}/force-unlock` | POST | ✅ | ❌ | ❌ |
| `GET /admin/{state_id}/versions` | GET | ✅ | ✅ | ✅ |
| `POST /admin/{state_id}/rollback` | POST | ✅ | ❌ | ❌ |
| `POST /admin/backup` | POST | ✅ | ❌ | ❌ |
| `GET /admin/backups` | GET | ✅ | ❌ | ❌ |
| `POST /admin/restore` | POST | ✅ | ❌ | ❌ |

## User Management

### Quick Commands

```bash
# Create users with different roles
make user-create USERNAME=admin PASSWORD=secure_pass ROLE=admin
make user-create USERNAME=developer PASSWORD=dev_pass ROLE=user
make user-create USERNAME=viewer PASSWORD=view_pass ROLE=readonly

# List users
make user-list

# Change user role
make user-change-role USERNAME=developer ROLE=admin

# Change password
make user-change-password USERNAME=developer PASSWORD=new_pass

# Toggle active/inactive
make user-toggle USERNAME=developer

# Delete user
make user-delete USERNAME=old_user FORCE=true
```

See [CLI.md](CLI.md) for detailed CLI documentation.

## Implementation

### Architecture

```
app/core/permissions.py        # Permission & Role definitions
app/models/database.py          # User model
app/repositories/user_repository.py  # User data access
app/services/auth_service.py    # Authentication & user management
app/api/dependencies.py         # RBAC middleware
app/api/middleware.py           # Authentication middleware
```

### Permission Check Flow

1. **Authentication Middleware** (`app/api/middleware.py`)
   - Validates credentials (Basic Auth)
   - Retrieves user from database
   - Stores user info in `request.state.user`

2. **Permission Dependency** (`app/api/dependencies.py`)
   - Checks if user has required permission
   - Returns `403 Forbidden` if permission denied

3. **Route Protection**
   ```python
   from app.api.dependencies import require_permission
   from app.core.permissions import Permission
   
   @router.get("/{state_id}")
   async def get_state(
       state_id: str,
       user_info: Annotated[dict, Depends(require_permission(Permission.STATE_READ))],
   ):
       # Only users with STATE_READ permission can access
       pass
   ```

### Adding Custom Permissions

1. Define permission in `app/core/permissions.py`:
   ```python
   class Permission(str, Enum):
       MY_CUSTOM_PERMISSION = "custom:permission"
   ```

2. Assign to roles:
   ```python
   ROLE_PERMISSIONS: dict[UserRole, list[Permission]] = {
       UserRole.ADMIN: [
           # ... existing permissions ...
           Permission.MY_CUSTOM_PERMISSION,
       ],
   }
   ```

3. Protect route:
   ```python
   @router.post("/custom")
   async def custom_endpoint(
       _: Annotated[dict, Depends(require_permission(Permission.MY_CUSTOM_PERMISSION))],
   ):
       # Protected logic
       pass
   ```

## Security Considerations

- **Passwords**: Hashed using bcrypt via `passlib`
- **Authentication**: Basic Auth over HTTPS (production)
- **Session Management**: Stateless (no sessions, auth on every request)
- **Rate Limiting**: Configured via `RATE_LIMIT_PER_MINUTE` environment variable
- **Audit Logging**: All operations logged with user ID and IP address

## Production Recommendations

1. **Use strong passwords**: Minimum 12 characters, mixed case, numbers, symbols
2. **HTTPS only**: Never use Basic Auth over HTTP in production
3. **Rotate credentials**: Implement regular password rotation policy
4. **Principle of least privilege**: Use `readonly` for monitoring, `user` for operations
5. **Audit regularly**: Review audit logs for suspicious activity
6. **Backup user data**: Include users table in backup strategy

## References

- [CLI Documentation](CLI.md)
- [OpenTofu HTTP Backend Specification](https://opentofu.org/docs/language/settings/backends/http/)
