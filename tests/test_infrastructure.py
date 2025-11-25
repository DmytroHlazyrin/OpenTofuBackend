"""Tests for infrastructure layer components.

Note: These are unit tests for infrastructure providers.
They test initialization and configuration, not actual functionality.
For integration tests, see test_api.py.
"""

import pytest

pytestmark = pytest.mark.unit  # Mark all tests in this module as unit tests

from app.infrastructure import (
    AbstractStorageProvider,
    CacheProvider,
    DatabaseProvider,
    MinIOStorageProvider,
    S3StorageProvider,
    create_storage_provider,
)


class TestDatabaseProvider:
    """Tests for DatabaseProvider."""

    def test_database_provider_initialization(self) -> None:
        """Test database provider can be initialized."""
        db = DatabaseProvider()
        assert db is not None
        assert db._database_url is not None

    def test_database_provider_engine_creation(self) -> None:
        """Test database engine is created lazily."""
        db = DatabaseProvider()
        assert db._engine is None
        engine = db.engine
        assert engine is not None
        assert db._engine is engine  # Same instance

    def test_database_provider_session_factory(self) -> None:
        """Test session factory is created."""
        db = DatabaseProvider()
        factory = db.session_factory
        assert factory is not None


class TestCacheProvider:
    """Tests for CacheProvider."""

    def test_cache_provider_initialization(self) -> None:
        """Test cache provider can be initialized."""
        cache = CacheProvider()
        assert cache is not None
        assert cache._redis_url is not None

    def test_cache_provider_pool_creation(self) -> None:
        """Test connection pool is created lazily."""
        cache = CacheProvider()
        assert cache._pool is None
        pool = cache.pool
        assert pool is not None
        assert cache._pool is pool  # Same instance


class TestStorageProviders:
    """Tests for storage providers."""

    def test_abstract_storage_provider_is_abstract(self) -> None:
        """Test AbstractStorageProvider cannot be instantiated."""
        with pytest.raises(TypeError):
            AbstractStorageProvider({})  # type: ignore

    def test_minio_storage_provider_validation(self) -> None:
        """Test MinIO provider validates configuration."""
        with pytest.raises(ValueError, match="Missing required MinIO configuration"):
            MinIOStorageProvider({})

    def test_minio_storage_provider_initialization(self) -> None:
        """Test MinIO provider can be initialized with valid config."""
        config = {
            "endpoint": "localhost:9000",
            "access_key": "minioadmin",
            "secret_key": "minioadmin",
            "bucket": "test-bucket",
        }
        provider = MinIOStorageProvider(config)
        assert provider is not None
        assert provider._bucket == "test-bucket"

    def test_s3_storage_provider_validation(self) -> None:
        """Test S3 provider validates configuration."""
        with pytest.raises(ValueError, match="Missing required S3"):
            S3StorageProvider({})

    def test_s3_storage_provider_initialization(self) -> None:
        """Test S3 provider can be initialized with valid config."""
        config = {
            "bucket": "test-bucket",
            "access_key_id": "test-key",
            "secret_access_key": "test-secret",
            "region": "us-east-1",
        }
        provider = S3StorageProvider(config)
        assert provider is not None
        assert provider._bucket == "test-bucket"

    def test_s3_storage_provider_with_iam_role(self) -> None:
        """Test S3 provider can use IAM role."""
        config = {
            "bucket": "test-bucket",
            "use_iam_role": True,
        }
        provider = S3StorageProvider(config)
        assert provider is not None


class TestStorageFactory:
    """Tests for storage provider factory."""

    def test_create_minio_provider(self) -> None:
        """Test factory creates MinIO provider."""
        config = {
            "endpoint": "localhost:9000",
            "access_key": "minioadmin",
            "secret_key": "minioadmin",
            "bucket": "test-bucket",
        }
        provider = create_storage_provider("minio", config)
        assert isinstance(provider, MinIOStorageProvider)

    def test_create_s3_provider(self) -> None:
        """Test factory creates S3 provider."""
        config = {
            "bucket": "test-bucket",
            "access_key_id": "test-key",
            "secret_access_key": "test-secret",
        }
        provider = create_storage_provider("s3", config)
        assert isinstance(provider, S3StorageProvider)

    def test_create_provider_case_insensitive(self) -> None:
        """Test factory is case insensitive."""
        config = {
            "endpoint": "localhost:9000",
            "access_key": "minioadmin",
            "secret_key": "minioadmin",
            "bucket": "test-bucket",
        }
        provider = create_storage_provider("MINIO", config)
        assert isinstance(provider, MinIOStorageProvider)

    def test_create_provider_invalid_type(self) -> None:
        """Test factory raises error for invalid type."""
        with pytest.raises(ValueError, match="Unsupported storage type"):
            create_storage_provider("invalid", {})
