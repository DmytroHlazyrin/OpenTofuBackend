"""Lock service for managing state locks."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import StateLockError
from app.models.schemas import LockInfo
from app.repositories.lock_repository import LockRepository

logger = logging.getLogger(__name__)


class LockService:
    """Service for managing state locks with timeout handling."""

    def __init__(
        self,
        session: AsyncSession,
        lock_timeout_hours: int | None = None,
    ) -> None:
        """Initialize lock service.

        Args:
            session: Database session
            lock_timeout_hours: Lock timeout in hours (defaults to config)
        """
        self.session = session
        self.lock_repository = LockRepository(session)
        self.lock_timeout_hours = lock_timeout_hours or settings.lock_timeout_hours
        self.logger = logging.getLogger(__name__)

    def _generate_lock_id(self) -> str:
        """Generate a unique lock ID.

        Returns:
            Unique lock identifier
        """
        return str(uuid.uuid4())

    def _calculate_expiration(self) -> datetime:
        """Calculate lock expiration time.

        Returns:
            Expiration timestamp
        """
        return datetime.now(UTC) + timedelta(hours=self.lock_timeout_hours)

    def _ensure_aware(self, value: datetime) -> datetime:
        """Normalize datetimes to UTC-aware."""
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    async def acquire_lock(
        self,
        state_id: str,
        lock_info: LockInfo,
    ) -> LockInfo:
        """Acquire a lock for a state.

        Args:
            state_id: Unique state identifier
            lock_info: Lock information from client

        Returns:
            Lock response with lock details

        Raises:
            StateLockError: If state is already locked
        """
        self.logger.info("Attempting to acquire lock for state: %s", state_id)

        # Check if lock already exists
        existing_lock = await self.lock_repository.get_lock(state_id)
        if existing_lock:
            # Check if lock is expired
            if self._ensure_aware(
                existing_lock.expires_at,
            ) < datetime.now(UTC):
                self.logger.info(
                    "Existing lock for %s is expired, removing it",
                    state_id,
                )
                await self.lock_repository.delete_lock(state_id)
                await self.session.commit()
            else:
                self.logger.warning(
                    "State %s is already locked by %s",
                    state_id,
                    existing_lock.who,
                )
                lock_info_dict = {
                    "ID": existing_lock.lock_id,
                    "Operation": existing_lock.operation,
                    "Info": existing_lock.info or "",
                    "Who": existing_lock.who,
                    "Version": existing_lock.version or "",
                    "Created": existing_lock.created_at.isoformat(),
                    "Path": existing_lock.path or "",
                }
                raise StateLockError(
                    f"State '{state_id}' is already locked",
                    lock_info=lock_info_dict,
                )

        # Generate lock ID if not provided
        lock_id = lock_info.ID if lock_info.ID else self._generate_lock_id()
        expires_at = self._calculate_expiration()

        try:
            # Create new lock
            lock = await self.lock_repository.create_lock(
                state_id=state_id,
                lock_id=lock_id,
                operation=lock_info.Operation,
                who=lock_info.Who,
                expires_at=expires_at,
                info=lock_info.Info,
                version=lock_info.Version,
                path=lock_info.Path,
            )
            await self.session.commit()

            self.logger.info(
                "Successfully acquired lock for state %s by %s",
                state_id,
                lock_info.Who,
            )

            return LockInfo(
                ID=lock.lock_id,
                Operation=lock.operation,
                Info=lock.info or "",
                Who=lock.who,
                Version=lock.version or "",
                Created=self._ensure_aware(lock.created_at),
                Path=lock.path or "",
            )

        except IntegrityError as e:
            await self.session.rollback()
            self.logger.error(f"Failed to acquire lock for {state_id}: {e}")
            raise StateLockError(
                f"Failed to acquire lock for state '{state_id}': lock already exists"
            ) from e

    async def release_lock(
        self,
        state_id: str,
        lock_id: str,
    ) -> None:
        """Release a lock for a state.

        Args:
            state_id: Unique state identifier
            lock_id: Lock identifier to verify ownership

        Raises:
            StateLockError: If lock doesn't exist or lock_id doesn't match
        """
        self.logger.info("Attempting to release lock for state: %s", state_id)

        existing_lock = await self.lock_repository.get_lock(state_id)
        if not existing_lock:
            self.logger.warning("No lock found for state %s", state_id)
            raise StateLockError(f"No lock found for state '{state_id}'")

        # Verify lock ID matches
        if existing_lock.lock_id != lock_id:
            self.logger.error(
                f"Lock ID mismatch for state {state_id}: "
                f"expected {existing_lock.lock_id}, got {lock_id}"
            )
            raise StateLockError(
                f"Lock ID mismatch for state '{state_id}': cannot release lock"
            )

        # Delete the lock
        deleted = await self.lock_repository.delete_lock(state_id)
        await self.session.commit()

        if deleted:
            self.logger.info(
                "Successfully released lock for state %s",
                state_id,
            )
        else:
            self.logger.warning(
                "Lock for state %s was already released",
                state_id,
            )

    async def force_unlock(self, state_id: str) -> None:
        """Force unlock a state regardless of lock ID.

        Args:
            state_id: Unique state identifier

        Raises:
            StateLockError: If no lock exists
        """
        self.logger.warning("Force unlocking state: %s", state_id)

        existing_lock = await self.lock_repository.get_lock(state_id)
        if not existing_lock:
            self.logger.warning("No lock found for state %s", state_id)
            raise StateLockError(f"No lock found for state '{state_id}'")

        deleted = await self.lock_repository.delete_lock(state_id)
        await self.session.commit()

        if deleted:
            self.logger.info("Successfully force unlocked state %s", state_id)
        else:
            self.logger.warning(
                "Lock for state %s was already released",
                state_id,
            )

    async def get_lock_info(self, state_id: str) -> LockInfo | None:
        """Get lock information for a state.

        Args:
            state_id: Unique state identifier

        Returns:
            Lock information or None if not locked
        """
        lock = await self.lock_repository.get_lock(state_id)
        if not lock:
            return None

        # Check if lock is expired
        if self._ensure_aware(lock.expires_at) < datetime.now(UTC):
            self.logger.info("Lock for %s is expired", state_id)
            return None

        return LockInfo(
            ID=lock.lock_id,
            Operation=lock.operation,
            Info=lock.info or "",
            Who=lock.who,
            Version=lock.version or "",
            Created=self._ensure_aware(lock.created_at),
            Path=lock.path or "",
        )

    async def cleanup_expired_locks(self, batch_size: int = 100) -> int:
        """Clean up expired locks.

        Args:
            batch_size: Number of locks to clean up per batch

        Returns:
            Number of locks cleaned up
        """
        self.logger.info("Starting cleanup of expired locks")
        current_time = datetime.now(UTC)

        try:
            deleted_count = await self.lock_repository.cleanup_expired_locks(
                before=current_time,
                batch_size=batch_size,
            )
            await self.session.commit()

            if deleted_count > 0:
                self.logger.info("Cleaned up %s expired locks", deleted_count)
            else:
                self.logger.debug("No expired locks to clean up")

            return deleted_count

        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Failed to cleanup expired locks: {e}")
            raise

    async def is_locked(self, state_id: str) -> bool:
        """Check if a state is currently locked.

        Args:
            state_id: Unique state identifier

        Returns:
            True if state is locked and not expired, False otherwise
        """
        lock = await self.lock_repository.get_lock(state_id)
        if not lock:
            return False

        # Check if lock is expired
        if self._ensure_aware(lock.expires_at) < datetime.now(UTC):
            return False

        return True
