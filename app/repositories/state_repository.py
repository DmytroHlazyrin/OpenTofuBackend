"""State repository for managing state records."""

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import State, StateVersion
from app.repositories.base import BaseRepository


class StateRepository(BaseRepository[State]):
    """Repository for state operations."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize state repository.

        Args:
            session: Async database session
        """
        super().__init__(session, State)

    async def create_state_record(
        self,
        state_id: str,
        storage_key: str,
        content_hash: str,
        size_bytes: int,
        current_version: int = 1,
    ) -> State:
        """Create a new state record.

        Args:
            state_id: Unique state identifier
            storage_key: Key for storage location
            content_hash: SHA256 hash of content
            size_bytes: Size of state file in bytes
            current_version: Current version number (default: 1)

        Returns:
            Created state record
        """
        state = State(
            state_id=state_id,
            storage_key=storage_key,
            content_hash=content_hash,
            size_bytes=size_bytes,
            current_version=current_version,
        )
        return await self.create(state)

    async def get_state_record(self, state_id: str) -> State | None:
        """Get a state record by state_id.

        Args:
            state_id: Unique state identifier

        Returns:
            State record or None if not found
        """
        stmt = select(State).filter_by(state_id=state_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_state_record(
        self,
        state_id: str,
        storage_key: str | None = None,
        content_hash: str | None = None,
        size_bytes: int | None = None,
        current_version: int | None = None,
    ) -> State | None:
        """Update a state record.

        Args:
            state_id: Unique state identifier
            storage_key: New storage key (optional)
            content_hash: New content hash (optional)
            size_bytes: New size in bytes (optional)
            current_version: New version number (optional)

        Returns:
            Updated state record or None if not found
        """
        state = await self.get_state_record(state_id)
        if state is None:
            return None

        if storage_key is not None:
            state.storage_key = storage_key
        if content_hash is not None:
            state.content_hash = content_hash
        if size_bytes is not None:
            state.size_bytes = size_bytes
        if current_version is not None:
            state.current_version = current_version

        await self.session.flush()
        await self.session.refresh(state)
        return state

    async def delete_state_record(self, state_id: str) -> bool:
        """Delete a state record.

        Args:
            state_id: Unique state identifier

        Returns:
            True if deleted, False if not found
        """
        state = await self.get_state_record(state_id)
        if state is None:
            return False

        await self.session.delete(state)
        await self.session.flush()
        return True

    async def get_state_versions(
        self,
        state_id: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[StateVersion]:
        """Get version history for a state.

        Args:
            state_id: Unique state identifier
            limit: Maximum number of versions to return
            offset: Number of versions to skip

        Returns:
            List of state versions ordered by version descending
        """
        stmt = (
            select(StateVersion)
            .filter_by(state_id=state_id)
            .order_by(desc(StateVersion.version))
            .offset(offset)
        )

        if limit is not None:
            stmt = stmt.limit(limit)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def state_exists(self, state_id: str) -> bool:
        """Check if a state exists.

        Args:
            state_id: Unique state identifier

        Returns:
            True if state exists, False otherwise
        """
        return await self.exists(state_id=state_id)
