"""Pydantic schemas for API requests and responses."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class LockInfo(BaseModel):
    """Lock information schema."""

    ID: str = Field(..., description="Unique lock identifier")
    Operation: str = Field(..., description="Operation being performed")
    Info: str = Field(..., description="Additional information")
    Who: str = Field(..., description="User or system performing the operation")
    Version: str = Field(..., description="Version information")
    Created: datetime = Field(..., description="Lock creation timestamp")
    Path: str = Field(..., description="Path to the state")


class LockResponse(BaseModel):
    """Lock response schema."""

    lock_id: str
    state_id: str
    created_at: datetime
    expires_at: datetime


class StateResponse(BaseModel):
    """State response schema."""

    version: int
    terraform_version: str | None = None
    serial: int | None = None
    lineage: str | None = None
    outputs: dict[str, Any] | None = None
    resources: list[dict[str, Any]] | None = None


class StateVersion(BaseModel):
    """State version schema."""

    version: int
    created_at: datetime
    created_by: str | None = None
    content_hash: str
    size_bytes: int


class ErrorResponse(BaseModel):
    """Error response schema."""

    error: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    version: str
    timestamp: datetime
    services: dict[str, str]
