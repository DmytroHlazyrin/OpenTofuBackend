"""Lock repository for managing state locks."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import Lock
from app.repositories.base import BaseRepository


class LockRepository(BaseRepository[Lock]):
    """Repository for lock operations with atomic operations."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize lock repository.

        Args:
            session: Async database session
        """
        super().__init__(session, Lock)

    async def create_lock(
        self,
        state_id: str,
        lock_id: str,
        operation: str,
        who: str,
        expires_at: datetime,
        info: str | None = None,
        version: str | None = None,
        path: str | None = None,
    ) -> Lock:
        """Create a new lock atomically.

        Args:
            state_id: Unique state identifier
            lock_id: Unique lock identifier
            operation: Operation being performed
            who: User/system creating the lock
            expires_at: Lock expiration timestamp
            info: Additional information (optional)
            version: Version information (optional)
            path: Path information (optional)

        Returns:
            Created lock record

        Raises:
            IntegrityError: If lock already exists for state_id
        """
        lock = Lock(
            state_id=state_id,
            lock_id=lock_id,
            operation=operation,
            who=who,
            expires_at=expires_at,
            info=info,
            version=version,
            path=path,
        )
        return await self.create(lock)

    async def get_lock(self, state_id: str) -> Lock | None:
        """Get a lock by state_id.

        Args:
            state_id: Unique state identifier

        Returns:
            Lock record or None if not found
        """
        return await self.get_one(state_id=state_id)

    async def delete_lock(self, state_id: str) -> bool:
        """Delete a lock by state_id.

        Args:
            state_id: Unique state identifier

        Returns:
            True if deleted, False if not found
        """
        lock = await self.get_lock(state_id)
        if lock is None:
            return False

        await self.session.delete(lock)
        await self.session.flush()
        return True

    async def get_expired_locks(self, before: datetime) -> list[Lock]:
        """Get all locks that have expired before a given timestamp.

        Args:
            before: Timestamp to check expiration against

        Returns:
            List of expired locks
        """
        stmt = select(Lock).where(Lock.expires_at < before)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def cleanup_expired_locks(
        self, before: datetime, batch_size: int = 100
    ) -> int:
        """Clean up expired locks in batches.

        Args:
            before: Timestamp to check expiration against
            batch_size: Number of locks to delete per batch

        Returns:
            Total number of locks deleted
        """
        total_deleted = 0

        while True:
            # Delete in batches to avoid long-running transactions
            stmt = (
                delete(Lock)
                .where(Lock.expires_at < before)
                .execution_options(synchronize_session=False)
            )

            # Limit batch size using a subquery
            subquery = select(Lock.id).where(Lock.expires_at < before).limit(batch_size)
            stmt = stmt.where(Lock.id.in_(subquery))

            result = await self.session.execute(stmt)
            deleted_count = result.rowcount
            await self.session.flush()

            total_deleted += deleted_count

            # If we deleted fewer than batch_size, we're done
            if deleted_count < batch_size:
                break

        return total_deleted

    async def lock_exists(self, state_id: str) -> bool:
        """Check if a lock exists for a state.

        Args:
            state_id: Unique state identifier

        Returns:
            True if lock exists, False otherwise
        """
        return await self.exists(state_id=state_id)

    async def is_lock_expired(self, state_id: str, current_time: datetime) -> bool:
        """Check if a lock is expired.

        Args:
            state_id: Unique state identifier
            current_time: Current timestamp to check against

        Returns:
            True if lock is expired or doesn't exist, False if still valid
        """
        lock = await self.get_lock(state_id)
        if lock is None:
            return True
        return lock.expires_at < current_time
