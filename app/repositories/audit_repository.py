"""Audit repository for managing audit logs."""

from datetime import datetime
from typing import Any

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import AuditLog
from app.repositories.base import BaseRepository


class AuditRepository(BaseRepository[AuditLog]):
    """Repository for audit log operations."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize audit repository.

        Args:
            session: Async database session
        """
        super().__init__(session, AuditLog)

    async def create_audit_log(
        self,
        state_id: str,
        action: str,
        user_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Create a new audit log entry.

        Args:
            state_id: Unique state identifier
            action: Action performed
            user_id: User who performed the action (optional)
            ip_address: IP address of the request (optional)
            user_agent: User agent string (optional)
            request_id: Request ID for correlation (optional)
            details: Additional details as JSON (optional)

        Returns:
            Created audit log record
        """
        audit_log = AuditLog(
            state_id=state_id,
            action=action,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            details=details,
        )
        return await self.create(audit_log)

    async def get_audit_logs(
        self,
        state_id: str | None = None,
        action: str | None = None,
        user_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditLog]:
        """Get audit logs with filtering.

        Args:
            state_id: Filter by state identifier (optional)
            action: Filter by action type (optional)
            user_id: Filter by user ID (optional)
            limit: Maximum number of logs to return
            offset: Number of logs to skip

        Returns:
            List of audit logs ordered by created_at descending
        """
        stmt = select(AuditLog).order_by(desc(AuditLog.created_at))

        if state_id is not None:
            stmt = stmt.where(AuditLog.state_id == state_id)
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)
        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)

        stmt = stmt.offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_audit_logs_by_request_id(
        self,
        request_id: str,
    ) -> list[AuditLog]:
        """Get all audit logs for a specific request.

        Args:
            request_id: Request ID to filter by

        Returns:
            List of audit logs for the request
        """
        stmt = (
            select(AuditLog)
            .where(AuditLog.request_id == request_id)
            .order_by(AuditLog.created_at)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_audit_logs_by_date_range(
        self,
        start_date: datetime,
        end_date: datetime,
        state_id: str | None = None,
        action: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditLog]:
        """Get audit logs within a date range.

        Args:
            start_date: Start of date range
            end_date: End of date range
            state_id: Filter by state identifier (optional)
            action: Filter by action type (optional)
            limit: Maximum number of logs to return
            offset: Number of logs to skip

        Returns:
            List of audit logs within the date range
        """
        stmt = (
            select(AuditLog)
            .where(AuditLog.created_at >= start_date)
            .where(AuditLog.created_at <= end_date)
            .order_by(desc(AuditLog.created_at))
        )

        if state_id is not None:
            stmt = stmt.where(AuditLog.state_id == state_id)
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)

        stmt = stmt.offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_audit_logs(
        self,
        state_id: str | None = None,
        action: str | None = None,
        user_id: str | None = None,
    ) -> int:
        """Count audit logs with optional filtering.

        Args:
            state_id: Filter by state identifier (optional)
            action: Filter by action type (optional)
            user_id: Filter by user ID (optional)

        Returns:
            Number of matching audit logs
        """
        filters = {}
        if state_id is not None:
            filters["state_id"] = state_id
        if action is not None:
            filters["action"] = action
        if user_id is not None:
            filters["user_id"] = user_id

        return await self.count(**filters)

    async def cleanup_old_logs(
        self,
        before: datetime,
        batch_size: int = 1000,
    ) -> int:
        """Clean up audit logs older than a specific date in batches.

        Args:
            before: Delete logs created before this timestamp
            batch_size: Number of logs to delete per batch

        Returns:
            Total number of logs deleted
        """
        total_deleted = 0

        while True:
            # Delete in batches to avoid long-running transactions
            stmt = (
                delete(AuditLog)
                .where(AuditLog.created_at < before)
                .execution_options(synchronize_session=False)
            )

            # Limit batch size using a subquery
            subquery = (
                select(AuditLog.id)
                .where(AuditLog.created_at < before)
                .limit(batch_size)
            )
            stmt = stmt.where(AuditLog.id.in_(subquery))

            result = await self.session.execute(stmt)
            deleted_count = result.rowcount
            await self.session.flush()

            total_deleted += deleted_count

            # If we deleted fewer than batch_size, we're done
            if deleted_count < batch_size:
                break

        return total_deleted

    async def get_recent_actions_for_state(
        self,
        state_id: str,
        limit: int = 10,
    ) -> list[AuditLog]:
        """Get recent actions for a specific state.

        Args:
            state_id: Unique state identifier
            limit: Maximum number of logs to return

        Returns:
            List of recent audit logs for the state
        """
        stmt = (
            select(AuditLog)
            .where(AuditLog.state_id == state_id)
            .order_by(desc(AuditLog.created_at))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_actions_by_user(
        self,
        user_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditLog]:
        """Get all actions performed by a specific user.

        Args:
            user_id: User identifier
            limit: Maximum number of logs to return
            offset: Number of logs to skip

        Returns:
            List of audit logs for the user
        """
        stmt = (
            select(AuditLog)
            .where(AuditLog.user_id == user_id)
            .order_by(desc(AuditLog.created_at))
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
