"""Version repository for managing state versions."""

from datetime import datetime

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import StateVersion
from app.repositories.base import BaseRepository


class VersionRepository(BaseRepository[StateVersion]):
    """Repository for state version operations."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize version repository.

        Args:
            session: Async database session
        """
        super().__init__(session, StateVersion)

    async def create_version(
        self,
        state_id: str,
        version: int,
        storage_key: str,
        content_hash: str,
        size_bytes: int,
        created_by: str | None = None,
    ) -> StateVersion:
        """Create a new state version.

        Args:
            state_id: Unique state identifier
            version: Version number
            storage_key: Key for storage location
            content_hash: SHA256 hash of content
            size_bytes: Size of state file in bytes
            created_by: User who created the version (optional)

        Returns:
            Created state version record
        """
        state_version = StateVersion(
            state_id=state_id,
            version=version,
            storage_key=storage_key,
            content_hash=content_hash,
            size_bytes=size_bytes,
            created_by=created_by,
        )
        return await self.create(state_version)

    async def get_version(self, state_id: str, version: int) -> StateVersion | None:
        """Get a specific version of a state.

        Args:
            state_id: Unique state identifier
            version: Version number

        Returns:
            State version record or None if not found
        """
        return await self.get_one(state_id=state_id, version=version)

    async def get_latest_version(self, state_id: str) -> StateVersion | None:
        """Get the latest version of a state.

        Args:
            state_id: Unique state identifier

        Returns:
            Latest state version record or None if no versions exist
        """
        stmt = (
            select(StateVersion)
            .filter_by(state_id=state_id)
            .order_by(desc(StateVersion.version))
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_version_history(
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

    async def count_versions(self, state_id: str) -> int:
        """Count the number of versions for a state.

        Args:
            state_id: Unique state identifier

        Returns:
            Number of versions
        """
        return await self.count(state_id=state_id)

    async def get_next_version_number(self, state_id: str) -> int:
        """Get the next version number for a state.

        Args:
            state_id: Unique state identifier

        Returns:
            Next version number (1 if no versions exist)
        """
        latest = await self.get_latest_version(state_id)
        if latest is None:
            return 1
        return latest.version + 1

    async def delete_version(self, state_id: str, version: int) -> bool:
        """Delete a specific version.

        Args:
            state_id: Unique state identifier
            version: Version number

        Returns:
            True if deleted, False if not found
        """
        state_version = await self.get_version(state_id, version)
        if state_version is None:
            return False

        await self.session.delete(state_version)
        await self.session.flush()
        return True

    async def cleanup_old_versions(
        self,
        state_id: str,
        retention_count: int,
    ) -> int:
        """Clean up old versions keeping only the most recent ones.

        Args:
            state_id: Unique state identifier
            retention_count: Number of recent versions to keep

        Returns:
            Number of versions deleted
        """
        # Get versions to delete (all except the most recent retention_count)
        stmt = (
            select(StateVersion.id)
            .filter_by(state_id=state_id)
            .order_by(desc(StateVersion.version))
            .offset(retention_count)
        )
        result = await self.session.execute(stmt)
        version_ids_to_delete = [row[0] for row in result.all()]

        if not version_ids_to_delete:
            return 0

        # Delete old versions
        delete_stmt = delete(StateVersion).where(
            StateVersion.id.in_(version_ids_to_delete)
        )
        result = await self.session.execute(delete_stmt)
        await self.session.flush()
        return result.rowcount

    async def cleanup_versions_by_age(
        self,
        state_id: str,
        before: datetime,
        keep_latest: int = 1,
    ) -> int:
        """Clean up versions older than a specific date.

        Args:
            state_id: Unique state identifier
            before: Delete versions created before this timestamp
            keep_latest: Always keep this many latest versions regardless of age

        Returns:
            Number of versions deleted
        """
        # Get the version numbers of the latest versions to keep
        keep_stmt = (
            select(StateVersion.version)
            .filter_by(state_id=state_id)
            .order_by(desc(StateVersion.version))
            .limit(keep_latest)
        )
        keep_result = await self.session.execute(keep_stmt)
        versions_to_keep = [row[0] for row in keep_result.all()]

        # Delete old versions that are not in the keep list
        delete_stmt = (
            delete(StateVersion)
            .where(StateVersion.state_id == state_id)
            .where(StateVersion.created_at < before)
        )

        if versions_to_keep:
            delete_stmt = delete_stmt.where(
                StateVersion.version.not_in(versions_to_keep)
            )

        result = await self.session.execute(delete_stmt)
        await self.session.flush()
        return result.rowcount

    async def version_exists(self, state_id: str, version: int) -> bool:
        """Check if a specific version exists.

        Args:
            state_id: Unique state identifier
            version: Version number

        Returns:
            True if version exists, False otherwise
        """
        return await self.exists(state_id=state_id, version=version)
