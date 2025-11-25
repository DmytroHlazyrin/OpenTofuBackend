"""Application configuration."""

from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "OpenTofu HTTP Backend"
    app_version: str = "0.1.0"
    debug: bool = False

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://opentofu:opentofu_password@localhost:5432/opentofu_backend",
        description="PostgreSQL database URL",
    )

    # Storage
    storage_type: str = Field(
        default="minio",
        description="Storage backend type (minio, s3)",
    )
    storage_config: dict[str, Any] = Field(
        default_factory=dict,
        description="Storage configuration",
    )

    # Redis
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL",
    )

    # Authentication
    auth_type: str = Field(
        default="basic",
        description="Authentication type (basic, bearer, mtls)",
    )

    # Logging
    log_level: str = Field(
        default="INFO",
        description="Logging level",
    )

    # Observability
    jaeger_agent_host: str = Field(
        default="localhost",
        description="Jaeger agent host",
    )
    jaeger_agent_port: int = Field(
        default=6831,
        description="Jaeger agent port",
    )
    prometheus_port: int = Field(
        default=8001,
        description="Prometheus metrics port",
    )
    sentry_dsn: str | None = Field(
        default=None,
        description="Sentry DSN for error tracking",
    )

    # Performance
    max_state_size_mb: int = Field(
        default=100,
        description="Maximum state file size in MB",
    )
    lock_timeout_hours: int = Field(
        default=1,
        description="Lock timeout in hours",
    )
    lock_cleanup_interval_seconds: int = Field(
        default=300,
        description="Interval for expired locks cleanup in seconds",
    )
    rate_limit_per_minute: int = Field(
        default=100,
        description="Rate limit per minute",
    )

    # Database Connection Pool
    db_pool_size: int = Field(
        default=10,
        description="Database connection pool size",
    )
    db_max_overflow: int = Field(
        default=20,
        description="Database max overflow connections",
    )

    # Redis Connection Pool
    redis_max_connections: int = Field(
        default=20,
        description="Redis max connections in pool",
    )

    # MinIO/S3 Configuration
    minio_endpoint: str = Field(
        default="localhost:9000",
        description="MinIO endpoint",
    )
    minio_access_key: str = Field(
        default="minioadmin",
        description="MinIO access key",
    )
    minio_secret_key: str = Field(
        default="minioadmin",
        description="MinIO secret key",
    )
    minio_bucket: str = Field(
        default="terraform-states",
        description="MinIO bucket name",
    )
    minio_secure: bool = Field(
        default=False,
        description="Use HTTPS for MinIO",
    )

    # S3 Configuration
    s3_bucket: str = Field(
        default="terraform-states",
        description="S3 bucket name",
    )
    s3_region: str = Field(
        default="us-east-1",
        description="S3 region",
    )
    s3_access_key_id: str | None = Field(
        default=None,
        description="S3 access key ID",
    )
    s3_secret_access_key: str | None = Field(
        default=None,
        description="S3 secret access key",
    )
    s3_endpoint_url: str | None = Field(
        default=None,
        description="Custom S3 endpoint URL",
    )
    s3_use_iam_role: bool = Field(
        default=False,
        description="Use IAM role for S3 authentication",
    )

    @field_validator("storage_type")
    @classmethod
    def validate_storage_type(cls, v: str) -> str:
        """Validate storage type."""
        allowed = ["minio", "s3"]
        if v not in allowed:
            msg = f"storage_type must be one of {allowed}"
            raise ValueError(msg)
        return v

    @field_validator("auth_type")
    @classmethod
    def validate_auth_type(cls, v: str) -> str:
        """Validate authentication type."""
        allowed = ["basic", "bearer", "mtls"]
        if v not in allowed:
            msg = f"auth_type must be one of {allowed}"
            raise ValueError(msg)
        return v


settings = Settings()
