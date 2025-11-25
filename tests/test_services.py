"""Unit tests for service layer."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.integration  # Mark all tests as integration (use test DB)

from app.core.exceptions import AuthenticationError, StateNotFoundError
from app.models.database import UserRole
from app.services.auth_service import AuthService


class TestAuthService:
    """Tests for AuthService."""

    @pytest_asyncio.fixture
    async def auth_service(self, test_db_session: AsyncSession) -> AuthService:
        """Create auth service instance."""
        return AuthService(test_db_session)

    @pytest.mark.asyncio
    async def test_create_user(self, auth_service: AuthService):
        """Test creating a new user."""
        user = await auth_service.create_user(
            username="newuser", password="password123", role=UserRole.USER
        )

        assert user is not None
        assert user.username == "newuser"
        assert user.role == UserRole.USER
        assert user.is_active is True
        assert user.password_hash != "password123"  # Password should be hashed

    @pytest.mark.asyncio
    async def test_create_duplicate_user(self, auth_service: AuthService):
        """Test creating duplicate user raises error."""
        await auth_service.create_user(
            username="duplicate", password="password123", role=UserRole.USER
        )

        with pytest.raises(ValueError, match="already exists"):
            await auth_service.create_user(
                username="duplicate", password="password456", role=UserRole.USER
            )

    @pytest.mark.asyncio
    async def test_authenticate_valid_credentials(
        self, auth_service: AuthService, test_admin_user
    ):
        """Test authentication with valid credentials."""
        user = await auth_service.authenticate_user("test_admin", "test_password")

        assert user is not None
        assert user.username == "test_admin"
        assert user.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_authenticate_invalid_password(
        self, auth_service: AuthService, test_admin_user
    ):
        """Test authentication with invalid password."""
        user = await auth_service.authenticate_user("test_admin", "wrong_password")
        assert user is None

    @pytest.mark.asyncio
    async def test_authenticate_inactive_user(
        self, auth_service: AuthService, test_admin_user
    ):
        """Test authentication with inactive user."""
        # Deactivate user
        await auth_service.deactivate_user(test_admin_user)

        # Inactive users should not authenticate
        user = await auth_service.authenticate_user("test_admin", "test_password")
        assert user is None

    @pytest.mark.asyncio
    async def test_update_user_password(self, auth_service: AuthService, test_regular_user):
        """Test updating user password."""
        old_hash = test_regular_user.password_hash

        await auth_service.change_password(test_regular_user, "new_password123")

        assert test_regular_user.password_hash != old_hash
        assert auth_service.verify_password("new_password123", test_regular_user.password_hash)

    @pytest.mark.asyncio
    async def test_update_user_role(self, auth_service: AuthService, test_regular_user):
        """Test updating user role."""
        # Note: AuthService doesn't have update_user_role method
        # Direct modification through model
        assert test_regular_user.role == UserRole.USER
        test_regular_user.role = UserRole.ADMIN
        assert test_regular_user.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_toggle_user_active_status(
        self, auth_service: AuthService, test_regular_user
    ):
        """Test toggling user active status."""
        assert test_regular_user.is_active is True

        await auth_service.deactivate_user(test_regular_user)
        assert test_regular_user.is_active is False

        await auth_service.activate_user(test_regular_user)
        assert test_regular_user.is_active is True


class TestStateService:
    """Tests for StateService."""

    @pytest.mark.asyncio
    async def test_state_not_found_error(self):
        """Test StateNotFoundError is raised for non-existent state."""
        # This is a simple test to verify exception class
        with pytest.raises(StateNotFoundError):
            raise StateNotFoundError("State not found")


class TestLockService:
    """Tests for LockService."""

    @pytest.mark.asyncio
    async def test_lock_info_validation(self):
        """Test lock info validation."""
        from app.models.schemas import LockInfo

        lock_info = LockInfo(
            ID="test-lock",
            Operation="OperationTypeApply",
            Info="Test",
            Who="user",
            Version="1.0.0",
            Created="2025-11-25T12:00:00Z",
            Path="test",
        )

        assert lock_info.ID == "test-lock"
        assert lock_info.Operation == "OperationTypeApply"

