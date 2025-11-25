"""Authentication service for user management and password handling."""

from datetime import UTC, datetime

from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.permissions import UserRole
from app.models.database import User
from app.repositories.user_repository import UserRepository

logger = get_logger(__name__)

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthService:
    """Service for authentication and user management."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize auth service.

        Args:
            session: Database session
        """
        self.session = session
        self.user_repository = UserRepository(session)

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password using bcrypt.

        Args:
            password: Plain text password

        Returns:
            Hashed password
        """
        return pwd_context.hash(password)

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash.

        Args:
            plain_password: Plain text password
            hashed_password: Hashed password to verify against

        Returns:
            True if password matches, False otherwise
        """
        return pwd_context.verify(plain_password, hashed_password)

    async def authenticate_user(self, username: str, password: str) -> User | None:
        """Authenticate user with username and password.

        Args:
            username: Username
            password: Plain text password

        Returns:
            User if authentication successful, None otherwise
        """
        user = await self.user_repository.get_active_by_username(username)

        if not user:
            logger.warning(f"Authentication failed: user '{username}' not found")
            return None

        if not user.is_active:
            logger.warning(f"Authentication failed: user '{username}' is inactive")
            return None

        if not self.verify_password(password, user.password_hash):
            logger.warning(
                f"Authentication failed: invalid password for user '{username}'"
            )
            return None

        # Update last login timestamp
        user.last_login_at = datetime.now(UTC)
        await self.session.commit()

        logger.info(f"User '{username}' authenticated successfully")
        return user

    async def create_user(
        self,
        username: str,
        password: str,
        role: UserRole = UserRole.USER,
        is_active: bool = True,
    ) -> User:
        """Create a new user.

        Args:
            username: Username
            password: Plain text password (will be hashed)
            role: User role
            is_active: Whether user is active

        Returns:
            Created user

        Raises:
            ValueError: If username already exists
        """
        # Check if username already exists
        if await self.user_repository.username_exists(username):
            raise ValueError(f"Username '{username}' already exists")

        # Hash password
        password_hash = self.hash_password(password)

        # Create user
        user = User(
            username=username,
            password_hash=password_hash,
            role=role,
            is_active=is_active,
        )

        await self.user_repository.create(user)
        logger.info(f"User '{username}' created with role '{role}'")

        return user

    async def change_password(self, user: User, new_password: str) -> None:
        """Change user's password.

        Args:
            user: User to update
            new_password: New plain text password

        """
        user.password_hash = self.hash_password(new_password)
        await self.session.merge(user)
        await self.session.commit()
        logger.info(f"Password changed for user '{user.username}'")

    async def deactivate_user(self, user: User) -> None:
        """Deactivate a user.

        Args:
            user: User to deactivate
        """
        user.is_active = False
        await self.session.merge(user)
        await self.session.commit()
        logger.info(f"User '{user.username}' deactivated")

    async def activate_user(self, user: User) -> None:
        """Activate a user.

        Args:
            user: User to activate
        """
        user.is_active = True
        await self.session.merge(user)
        await self.session.commit()
        logger.info(f"User '{user.username}' activated")
