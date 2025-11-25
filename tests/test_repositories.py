"""Tests for repository layer components.

Note: These tests use PostgreSQL test database (same as integration tests).
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import State
from app.repositories import (
    AuditRepository,
    BaseRepository,
    LockRepository,
    StateRepository,
    VersionRepository,
)

pytestmark = pytest.mark.integration  # All tests require PostgreSQL


class TestBaseRepository:
    """Tests for BaseRepository."""

    @pytest.mark.asyncio
    async def test_create(self, test_db_session: AsyncSession) -> None:
        """Test creating a record."""
        repo = BaseRepository(test_db_session, State)
        state = State(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        created = await repo.create(state)
        assert created.id is not None
        assert created.state_id == "test-state"

    @pytest.mark.asyncio
    async def test_get_by_id(self, test_db_session: AsyncSession) -> None:
        """Test getting a record by ID."""
        repo = BaseRepository(test_db_session, State)
        state = State(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        created = await repo.create(state)
        await test_db_session.commit()

        found = await repo.get_by_id(created.id)
        assert found is not None
        assert found.state_id == "test-state"

    @pytest.mark.asyncio
    async def test_get_one(self, test_db_session: AsyncSession) -> None:
        """Test getting a single record by filter."""
        repo = BaseRepository(test_db_session, State)
        state = State(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await repo.create(state)
        await test_db_session.commit()

        found = await repo.get_one(state_id="test-state")
        assert found is not None
        assert found.state_id == "test-state"

    @pytest.mark.asyncio
    async def test_get_all(self, test_db_session: AsyncSession) -> None:
        """Test getting all records with pagination."""
        repo = BaseRepository(test_db_session, State)
        for i in range(5):
            state = State(
                state_id=f"test-state-{i}",
                storage_key=f"test-key-{i}",
                content_hash=f"hash{i}",
                size_bytes=100,
            )
            await repo.create(state)
        await test_db_session.commit()

        all_states = await repo.get_all()
        assert len(all_states) == 5

        paginated = await repo.get_all(limit=2, offset=1)
        assert len(paginated) == 2

    @pytest.mark.asyncio
    async def test_count(self, test_db_session: AsyncSession) -> None:
        """Test counting records."""
        repo = BaseRepository(test_db_session, State)
        for i in range(3):
            state = State(
                state_id=f"test-state-{i}",
                storage_key=f"test-key-{i}",
                content_hash=f"hash{i}",
                size_bytes=100,
            )
            await repo.create(state)
        await test_db_session.commit()

        count = await repo.count()
        assert count == 3

    @pytest.mark.asyncio
    async def test_exists(self, test_db_session: AsyncSession) -> None:
        """Test checking if record exists."""
        repo = BaseRepository(test_db_session, State)
        state = State(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await repo.create(state)
        await test_db_session.commit()

        assert await repo.exists(state_id="test-state")
        assert not await repo.exists(state_id="nonexistent")


class TestStateRepository:
    """Tests for StateRepository."""

    @pytest.mark.asyncio
    async def test_create_state_record(self, test_db_session: AsyncSession) -> None:
        """Test creating a state record."""
        repo = StateRepository(test_db_session)
        state = await repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        assert state.id is not None
        assert state.state_id == "test-state"
        assert state.current_version == 1

    @pytest.mark.asyncio
    async def test_get_state_record(self, test_db_session: AsyncSession) -> None:
        """Test getting a state record."""
        repo = StateRepository(test_db_session)
        await repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await test_db_session.commit()

        state = await repo.get_state_record("test-state")
        assert state is not None
        assert state.state_id == "test-state"

    @pytest.mark.asyncio
    async def test_update_state_record(self, test_db_session: AsyncSession) -> None:
        """Test updating a state record."""
        repo = StateRepository(test_db_session)
        await repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await test_db_session.commit()

        updated = await repo.update_state_record(
            state_id="test-state",
            content_hash="new-hash",
            current_version=2,
        )
        assert updated is not None
        assert updated.content_hash == "new-hash"
        assert updated.current_version == 2

    @pytest.mark.asyncio
    async def test_delete_state_record(self, test_db_session: AsyncSession) -> None:
        """Test deleting a state record."""
        repo = StateRepository(test_db_session)
        await repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await test_db_session.commit()

        deleted = await repo.delete_state_record("test-state")
        assert deleted is True

        state = await repo.get_state_record("test-state")
        assert state is None


class TestLockRepository:
    """Tests for LockRepository."""

    @pytest.mark.asyncio
    async def test_create_lock(self, test_db_session: AsyncSession) -> None:
        """Test creating a lock."""
        # First create a state
        state_repo = StateRepository(test_db_session)
        await state_repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await test_db_session.commit()

        # Create lock
        repo = LockRepository(test_db_session)
        expires_at = datetime.now(UTC) + timedelta(hours=1)
        lock = await repo.create_lock(
            state_id="test-state",
            lock_id="lock-123",
            operation="apply",
            who="user@example.com",
            expires_at=expires_at,
        )
        assert lock.id is not None
        assert lock.state_id == "test-state"
        assert lock.lock_id == "lock-123"

    @pytest.mark.asyncio
    async def test_get_lock(self, test_db_session: AsyncSession) -> None:
        """Test getting a lock."""
        # Create state and lock
        state_repo = StateRepository(test_db_session)
        await state_repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )

        repo = LockRepository(test_db_session)
        expires_at = datetime.now(UTC) + timedelta(hours=1)
        await repo.create_lock(
            state_id="test-state",
            lock_id="lock-123",
            operation="apply",
            who="user@example.com",
            expires_at=expires_at,
        )
        await test_db_session.commit()

        lock = await repo.get_lock("test-state")
        assert lock is not None
        assert lock.lock_id == "lock-123"

    @pytest.mark.asyncio
    async def test_delete_lock(self, test_db_session: AsyncSession) -> None:
        """Test deleting a lock."""
        # Create state and lock
        state_repo = StateRepository(test_db_session)
        await state_repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )

        repo = LockRepository(test_db_session)
        expires_at = datetime.now(UTC) + timedelta(hours=1)
        await repo.create_lock(
            state_id="test-state",
            lock_id="lock-123",
            operation="apply",
            who="user@example.com",
            expires_at=expires_at,
        )
        await test_db_session.commit()

        deleted = await repo.delete_lock("test-state")
        assert deleted is True

        lock = await repo.get_lock("test-state")
        assert lock is None


class TestVersionRepository:
    """Tests for VersionRepository."""

    @pytest.mark.asyncio
    async def test_create_version(self, test_db_session: AsyncSession) -> None:
        """Test creating a version."""
        # Create state first
        state_repo = StateRepository(test_db_session)
        await state_repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )
        await test_db_session.commit()

        # Create version
        repo = VersionRepository(test_db_session)
        version = await repo.create_version(
            state_id="test-state",
            version=1,
            storage_key="test-key-v1",
            content_hash="abc123",
            size_bytes=100,
        )
        assert version.id is not None
        assert version.version == 1

    @pytest.mark.asyncio
    async def test_get_version_history(self, test_db_session: AsyncSession) -> None:
        """Test getting version history."""
        # Create state
        state_repo = StateRepository(test_db_session)
        await state_repo.create_state_record(
            state_id="test-state",
            storage_key="test-key",
            content_hash="abc123",
            size_bytes=100,
        )

        # Create multiple versions
        repo = VersionRepository(test_db_session)
        for i in range(1, 4):
            await repo.create_version(
                state_id="test-state",
                version=i,
                storage_key=f"test-key-v{i}",
                content_hash=f"hash{i}",
                size_bytes=100,
            )
        await test_db_session.commit()

        history = await repo.get_version_history("test-state")
        assert len(history) == 3
        assert history[0].version == 3  # Most recent first


class TestAuditRepository:
    """Tests for AuditRepository."""

    @pytest.mark.asyncio
    async def test_create_audit_log(self, test_db_session: AsyncSession) -> None:
        """Test creating an audit log."""
        repo = AuditRepository(test_db_session)
        log = await repo.create_audit_log(
            state_id="test-state",
            action="create",
            user_id="user@example.com",
            request_id="req-123",
        )
        assert log.id is not None
        assert log.action == "create"

    @pytest.mark.asyncio
    async def test_get_audit_logs(self, test_db_session: AsyncSession) -> None:
        """Test getting audit logs with filtering."""
        repo = AuditRepository(test_db_session)
        await repo.create_audit_log(
            state_id="test-state",
            action="create",
            user_id="user@example.com",
        )
        await repo.create_audit_log(
            state_id="test-state",
            action="update",
            user_id="user@example.com",
        )
        await test_db_session.commit()

        logs = await repo.get_audit_logs(state_id="test-state")
        assert len(logs) == 2

        create_logs = await repo.get_audit_logs(action="create")
        assert len(create_logs) == 1
        assert create_logs[0].action == "create"
