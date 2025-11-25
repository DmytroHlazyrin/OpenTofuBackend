"""Base repository class."""

from typing import Any, Generic, TypeVar

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Base repository with common CRUD operations and pagination."""

    def __init__(self, session: AsyncSession, model: type[ModelType]) -> None:
        """Initialize repository.

        Args:
            session: Async database session
            model: SQLAlchemy model class
        """
        self.session = session
        self.model = model

    async def create(self, instance: ModelType) -> ModelType:
        """Create a new record.

        Args:
            instance: Model instance to create

        Returns:
            Created instance with populated fields
        """
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def get_by_id(self, id_value: Any) -> ModelType | None:
        """Get a record by its primary key.

        Args:
            id_value: Primary key value

        Returns:
            Model instance or None if not found
        """
        return await self.session.get(self.model, id_value)

    async def get_one(self, **filters: Any) -> ModelType | None:
        """Get a single record by filters.

        Args:
            **filters: Column name and value pairs for filtering

        Returns:
            Model instance or None if not found
        """
        stmt = select(self.model).filter_by(**filters)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        *,
        offset: int = 0,
        limit: int | None = None,
        order_by: Any = None,
        **filters: Any,
    ) -> list[ModelType]:
        """Get all records with optional filtering and pagination.

        Args:
            offset: Number of records to skip
            limit: Maximum number of records to return
            order_by: Column to order by
            **filters: Column name and value pairs for filtering

        Returns:
            List of model instances
        """
        stmt = select(self.model).filter_by(**filters)

        if order_by is not None:
            stmt = stmt.order_by(order_by)

        stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, **filters: Any) -> int:
        """Count records matching filters.

        Args:
            **filters: Column name and value pairs for filtering

        Returns:
            Number of matching records
        """
        stmt = select(func.count()).select_from(self.model).filter_by(**filters)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def update_by_id(self, id_value: Any, **values: Any) -> ModelType | None:
        """Update a record by its primary key.

        Args:
            id_value: Primary key value
            **values: Column name and value pairs to update

        Returns:
            Updated instance or None if not found
        """
        instance = await self.get_by_id(id_value)
        if instance is None:
            return None

        for key, value in values.items():
            setattr(instance, key, value)

        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def update_many(self, filters: dict[str, Any], values: dict[str, Any]) -> int:
        """Update multiple records matching filters.

        Args:
            filters: Column name and value pairs for filtering
            values: Column name and value pairs to update

        Returns:
            Number of updated records
        """
        stmt = update(self.model).filter_by(**filters).values(**values)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount

    async def delete_by_id(self, id_value: Any) -> bool:
        """Delete a record by its primary key.

        Args:
            id_value: Primary key value

        Returns:
            True if deleted, False if not found
        """
        instance = await self.get_by_id(id_value)
        if instance is None:
            return False

        await self.session.delete(instance)
        await self.session.flush()
        return True

    async def delete_many(self, **filters: Any) -> int:
        """Delete multiple records matching filters.

        Args:
            **filters: Column name and value pairs for filtering

        Returns:
            Number of deleted records
        """
        stmt = delete(self.model).filter_by(**filters)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount

    async def exists(self, **filters: Any) -> bool:
        """Check if a record exists matching filters.

        Args:
            **filters: Column name and value pairs for filtering

        Returns:
            True if exists, False otherwise
        """
        stmt = select(func.count()).select_from(self.model).filter_by(**filters)
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    def build_query(self, **filters: Any) -> Select:
        """Build a base query with filters.

        Args:
            **filters: Column name and value pairs for filtering

        Returns:
            SQLAlchemy select statement
        """
        return select(self.model).filter_by(**filters)

    async def commit(self) -> None:
        """Commit the current transaction."""
        await self.session.commit()

    async def rollback(self) -> None:
        """Rollback the current transaction."""
        await self.session.rollback()

    async def refresh(self, instance: ModelType) -> None:
        """Refresh an instance from the database.

        Args:
            instance: Model instance to refresh
        """
        await self.session.refresh(instance)
