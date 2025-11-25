"""User repository for database operations."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository for user-related database operations."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize user repository.

        Args:
            session: Database session
        """
        super().__init__(session, User)

    async def get_by_username(self, username: str) -> User | None:
        """Get user by username.

        Args:
            username: Username to search for

        Returns:
            User if found, None otherwise
        """
        query = select(User).where(User.username == username)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_by_username(self, username: str) -> User | None:
        """Get active user by username.

        Args:
            username: Username to search for

        Returns:
            Active user if found, None otherwise
        """
        query = select(User).where(User.username == username, User.is_active)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def username_exists(self, username: str) -> bool:
        """Check if username already exists.

        Args:
            username: Username to check

        Returns:
            True if username exists, False otherwise
        """
        user = await self.get_by_username(username)
        return user is not None

    async def get_all(self) -> list[User]:
        """Get all users.

        Returns:
            List of all users
        """
        query = select(User).order_by(User.created_at.desc())
        result = await self.session.execute(query)
        return list(result.scalars().all())
