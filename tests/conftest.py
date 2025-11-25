"""Pytest configuration and fixtures.

Strategy: Override settings to use test database and mock external services.
All components automatically use lightweight test infrastructure.
"""

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from app.core.exceptions import StorageError
import app.infrastructure.storage as storage_module
from app.infrastructure.storage import AbstractStorageProvider
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Override settings BEFORE any app imports
from app.core.config import settings

# Replace database URL to use local SQLite file for tests
TEST_DB_PATH = Path(__file__).resolve().parent / "test.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

ASYNC_DB_URL = f"sqlite+aiosqlite:///{TEST_DB_PATH}"
SYNC_DB_URL = f"sqlite:///{TEST_DB_PATH}"

settings.database_url = ASYNC_DB_URL

# Customize database provider to use SQLite-friendly engine settings
import app.infrastructure.database as database_module  # noqa: E402


class TestDatabaseProvider(database_module.DatabaseProvider):
    """Database provider tuned for SQLite in tests."""

    def _create_engine(self) -> AsyncEngine:  # type: ignore[override]
        if self._database_url.startswith("sqlite+aiosqlite://"):
            return create_async_engine(
                self._database_url,
                echo=settings.debug,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        return super()._create_engine()


database_module.db_provider = TestDatabaseProvider(settings.database_url)


class InMemoryStorageProvider(AbstractStorageProvider):
    """In-memory storage backend for tests."""

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}
        super().__init__({})

    def _validate_config(self) -> None:  # type: ignore[override]
        return None

    async def store(
        self,
        key: str,
        content: bytes,
    ) -> str:  # type: ignore[override]
        self._data[key] = content
        return key

    async def retrieve(
        self,
        key: str,
    ) -> bytes:  # type: ignore[override]
        if key not in self._data:
            raise StorageError(f"State not found for key: {key}")
        return self._data[key]

    async def delete(
        self,
        key: str,
    ) -> None:  # type: ignore[override]
        self._data.pop(key, None)

    async def list(
        self,
        prefix: str = "",
    ) -> list[str]:  # type: ignore[override]
        return [k for k in self._data if k.startswith(prefix)]

    async def exists(
        self,
        key: str,
    ) -> bool:  # type: ignore[override]
        return key in self._data

    async def health_check(self) -> bool:  # type: ignore[override]
        return True


storage_module.storage_provider = InMemoryStorageProvider()

import app.infrastructure as infrastructure_package  # noqa: E402

infrastructure_package.db_provider = database_module.db_provider
infrastructure_package.storage_provider = storage_module.storage_provider

# Mock observability BEFORE importing app.main
# (it calls setup_tracing on import)
import sys  # noqa: E402

# Create mock observability module
mock_obs = MagicMock()
mock_obs.setup_tracing = Mock()
mock_obs.instrument_app = Mock()
mock_obs.setup_logging = Mock()
sys.modules['app.core.observability'] = mock_obs

# Mock logging setup
import app.core.logging as logging_module  # noqa: E402
logging_module.setup_logging = Mock()

# Now safe to import app modules - they will use test database
from app.models.database import Base, User, UserRole  # noqa: E402

# Mock cache_provider to avoid Redis dependency in tests
from app.infrastructure import cache as cache_module  # noqa: E402
_mock_cache = MagicMock()
_mock_cache.health_check = AsyncMock(return_value=True)
_mock_cache.get = AsyncMock(return_value=None)
_mock_cache.set = AsyncMock(return_value=True)
_mock_cache.delete = AsyncMock(return_value=True)
_mock_cache.exists = AsyncMock(return_value=False)
_mock_cache.close = AsyncMock(return_value=None)
cache_module.cache_provider = _mock_cache

# Now import app - tracing and instrumentation will be no-op
from contextlib import asynccontextmanager  # noqa: E402
from app.main import app as _test_app  # noqa: E402
from app.api import middleware as middleware_module  # noqa: E402
from app.api import dependencies as dependencies_module  # noqa: E402

middleware_module.db_provider = database_module.db_provider
dependencies_module.db_provider = database_module.db_provider
dependencies_module.storage_provider = storage_module.storage_provider
AuditMiddleware = middleware_module.AuditMiddleware

# Remove heavy audit middleware to avoid background DB writes during tests
_test_app.user_middleware = [
    middleware
    for middleware in _test_app.user_middleware
    if middleware.cls is not AuditMiddleware
]
_test_app.middleware_stack = _test_app.build_middleware_stack()


@asynccontextmanager
async def _empty_lifespan(app_instance):  # noqa: ANN001, ARG001
    """Empty lifespan for tests - no background tasks or health checks."""
    yield

# Replace lifespan in the app
_test_app.router.lifespan_context = _empty_lifespan

# ============================================================================
# DATABASE FIXTURES - Async SQLite
# ============================================================================


@pytest.fixture(scope="session")
def event_loop():
    """Create dedicated event loop for pytest-asyncio session fixtures."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncEngine:
    """Create async SQLite engine for tests."""
    engine = create_async_engine(
        settings.database_url,
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
def sync_engine():
    """Create sync engine that shares the same SQLite database file."""
    engine = create_engine(
        SYNC_DB_URL,
        connect_args={"check_same_thread": False},
    )
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def async_session_factory(
    test_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Async session factory for database tests."""
    return async_sessionmaker(bind=test_engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def test_db_session(
    async_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncSession:
    """Provide async SQLAlchemy session."""
    async with async_session_factory() as session:
        yield session


@pytest.fixture
def sync_db_session(sync_engine) -> Session:  # noqa: ANN001
    """Provide sync SQLAlchemy session for helper fixtures."""
    SessionLocal = sessionmaker(bind=sync_engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest_asyncio.fixture(autouse=True)
async def cleanup_database(test_engine: AsyncEngine):
    """Cleanup all tables after each test to isolate state."""
    yield
    async with test_engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


# ============================================================================
# SERVICE FIXTURES - Adapted for sync
# ============================================================================

@pytest_asyncio.fixture
async def auth_service(test_db_session: AsyncSession):  # noqa: ANN201
    """Create AuthService bound to async session."""
    from app.services.auth_service import AuthService

    return AuthService(test_db_session)


# ============================================================================
# USER FIXTURES - Manual creation for sync
# ============================================================================

@pytest.fixture
def test_admin_user(sync_db_session: Session) -> User:
    """Create admin user synchronously."""
    from app.services.auth_service import AuthService

    user = User(
        username="test_admin",
        password_hash=AuthService.hash_password("test_password"),
        role=UserRole.ADMIN,
        is_active=True,
    )
    sync_db_session.add(user)
    sync_db_session.commit()
    sync_db_session.refresh(user)
    return user


@pytest.fixture
def test_regular_user(sync_db_session: Session) -> User:
    """Create regular user synchronously."""
    from app.services.auth_service import AuthService

    user = User(
        username="test_user",
        password_hash=AuthService.hash_password("test_password"),
        role=UserRole.USER,
        is_active=True,
    )
    sync_db_session.add(user)
    sync_db_session.commit()
    sync_db_session.refresh(user)
    return user


@pytest.fixture
def test_readonly_user(sync_db_session: Session) -> User:
    """Create readonly user synchronously."""
    from app.services.auth_service import AuthService

    user = User(
        username="test_readonly",
        password_hash=AuthService.hash_password("test_password"),
        role=UserRole.READONLY,
        is_active=True,
    )
    sync_db_session.add(user)
    sync_db_session.commit()
    sync_db_session.refresh(user)
    return user


# ============================================================================
# API CLIENT FIXTURES
# ============================================================================

@pytest.fixture
def test_client(test_engine) -> TestClient:  # noqa: ANN001
    """Test client using main app with test infrastructure.

    Settings are overridden to use test database.
    Cache is mocked to avoid Redis dependency.
    Lifespan is replaced with empty version at module level.
    """
    # Use the pre-configured test app (_test_app)
    with TestClient(_test_app, raise_server_exceptions=True) as client:
        yield client

# ============================================================================
# AUTH FIXTURES
# ============================================================================


@pytest.fixture
def admin_auth_headers(test_admin_user) -> dict[str, str]:  # noqa: ANN001
    """Basic Auth headers for admin."""
    import base64
    credentials = base64.b64encode(
        b"test_admin:test_password",
    ).decode("utf-8")
    return {"Authorization": f"Basic {credentials}"}


@pytest.fixture
def user_auth_headers(test_regular_user) -> dict[str, str]:  # noqa: ANN001
    """Basic Auth headers for user."""
    import base64
    credentials = base64.b64encode(
        b"test_user:test_password",
    ).decode("utf-8")
    return {"Authorization": f"Basic {credentials}"}


@pytest.fixture
def readonly_auth_headers(  # noqa: ANN001
    test_readonly_user,
) -> dict[str, str]:
    """Basic Auth headers for readonly."""
    import base64
    credentials = base64.b64encode(
        b"test_readonly:test_password",
    ).decode("utf-8")
    return {"Authorization": f"Basic {credentials}"}


# ============================================================================
# TEST DATA FIXTURES
# ============================================================================

@pytest.fixture
def sample_state_content() -> dict[str, Any]:
    """Sample OpenTofu state content."""
    return {
        "version": 4,
        "terraform_version": "1.6.0",
        "serial": 1,
        "lineage": "test-lineage-123",
        "outputs": {},
        "resources": [],
    }


@pytest.fixture
def sample_lock_info() -> dict[str, Any]:
    """Sample lock information."""
    return {
        "ID": "test-lock-id-123",
        "Operation": "OperationTypeApply",
        "Info": "Test lock",
        "Who": "test-user",
        "Version": "1.6.0",
        "Created": "2025-11-25T12:00:00Z",
        "Path": "test-path",
    }
