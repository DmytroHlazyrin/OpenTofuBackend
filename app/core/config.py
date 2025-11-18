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
    rate_limit_per_minute: int = Field(
        default=100,
        description="Rate limit per minute",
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
