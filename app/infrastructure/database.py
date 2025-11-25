"""Database provider with async connection pooling."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.sql.expression import text

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class DatabaseProvider:
    """Database provider with connection pooling and session management."""

    def __init__(self, database_url: str | None = None) -> None:
        """Initialize database provider.

        Args:
            database_url: Database connection URL. If None, uses settings.database_url
        """
        self._database_url = database_url or settings.database_url
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    def _create_engine(self) -> AsyncEngine:
        """Create async SQLAlchemy engine with connection pooling.

        Returns:
            Configured async engine
        """
        return create_async_engine(
            self._database_url,
            echo=settings.debug,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_pre_ping=True,
            pool_recycle=3600,
        )

    @property
    def engine(self) -> AsyncEngine:
        """Get or create database engine.

        Returns:
            Async SQLAlchemy engine
        """
        if self._engine is None:
            self._engine = self._create_engine()
            logger.info("Database engine created")
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Get or create session factory.

        Returns:
            Async session factory
        """
        if self._session_factory is None:
            self._session_factory = async_sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False,
            )
            logger.info("Session factory created")
        return self._session_factory

    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get database session context manager.

        Yields:
            Async database session

        Example:
            async with db_provider.get_session() as session:
                result = await session.execute(query)
        """
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def health_check(self) -> bool:
        """Check database connection health.

        Returns:
            True if database is healthy, False otherwise
        """
        try:
            async with self.get_session() as session:
                await session.execute(text("SELECT 1"))
            logger.debug("Database health check passed")
            return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False

    async def close(self) -> None:
        """Close database connections and cleanup resources."""
        if self._engine is not None:
            await self._engine.dispose()
            logger.info("Database engine disposed")
            self._engine = None
            self._session_factory = None


# Global database provider instance
db_provider = DatabaseProvider()
