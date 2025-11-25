# Infrastructure Layer

This directory contains the infrastructure layer components for the OpenTofu HTTP Backend.

## Components

### Database Provider (`database.py`)
- Async SQLAlchemy engine with connection pooling
- Session factory for database operations
- Health check functionality
- Automatic connection management and cleanup

**Features:**
- Configurable connection pooling (via `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` environment variables)
- Pre-ping for connection validation
- Connection recycling (1 hour)
- Context manager for session handling with automatic commit/rollback

**Configuration:**
```bash
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/database
DB_POOL_SIZE=10          # Default: 10
DB_MAX_OVERFLOW=20       # Default: 20
```

### Abstract Storage Provider (`storage.py`)
- Base interface for all storage providers
- Defines contract for store, retrieve, delete, list, exists operations
- Configuration validation interface
- Factory function for creating storage providers

### MinIO Storage Provider (`minio_storage.py`)
- S3-compatible storage using MinIO
- Async operations with retry logic
- Automatic bucket creation
- Exponential backoff for failed operations

**Configuration via Environment Variables:**
```bash
STORAGE_TYPE=minio
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=terraform-states
MINIO_SECURE=false
```

**Or programmatically:**
```python
config = {
    "endpoint": "localhost:9000",
    "access_key": "minioadmin",
    "secret_key": "minioadmin",
    "bucket": "opentofu-states",
    "secure": False,  # Optional, default: False
    "region": None,   # Optional
    "max_retries": 3, # Optional, default: 3
    "retry_delay": 1.0 # Optional, default: 1.0
}
```

### S3 Storage Provider (`s3_storage.py`)
- AWS S3 storage with boto3
- Support for IAM roles and explicit credentials
- Async operations with retry logic
- Custom endpoint support for S3-compatible services

**Configuration via Environment Variables:**
```bash
STORAGE_TYPE=s3
S3_BUCKET=terraform-states
S3_REGION=us-east-1

# With explicit credentials
S3_ACCESS_KEY_ID=YOUR_ACCESS_KEY
S3_SECRET_ACCESS_KEY=YOUR_SECRET_KEY

# Or with IAM role
S3_USE_IAM_ROLE=true

# Custom endpoint (for S3-compatible services)
S3_ENDPOINT_URL=https://s3-compatible.example.com
```

**Or programmatically:**
```python
# With explicit credentials
config = {
    "bucket": "terraform-states",
    "access_key_id": "YOUR_ACCESS_KEY",
    "secret_access_key": "YOUR_SECRET_KEY",
    "region": "us-east-1",  # Optional, default: us-east-1
    "max_retries": 3,       # Optional, default: 3
    "retry_delay": 1.0      # Optional, default: 1.0
}

# With IAM role
config = {
    "bucket": "terraform-states",
    "use_iam_role": True,
    "region": "us-east-1"
}
```

### Cache Provider (`cache.py`)
- Redis-based caching with connection pooling
- TTL support for cached values
- Pattern-based invalidation
- Specialized methods for state metadata caching

**Features:**
- Configurable connection pooling (via `REDIS_MAX_CONNECTIONS` environment variable)
- JSON serialization/deserialization
- Default TTL: 1 hour
- Pattern matching for bulk invalidation

**Configuration:**
```bash
REDIS_URL=redis://localhost:6379/0
REDIS_MAX_CONNECTIONS=20  # Default: 20
```

## Usage

### Database Provider

```python
from app.infrastructure import db_provider

# Get a database session
async with db_provider.get_session() as session:
    result = await session.execute(query)
    # Session automatically commits on success, rolls back on error

# Health check
healthy = await db_provider.health_check()
```

### Storage Provider

```python
from app.infrastructure import create_storage_provider

# Create MinIO provider
config = {
    "endpoint": "localhost:9000",
    "access_key": "minioadmin",
    "secret_key": "minioadmin",
    "bucket": "opentofu-states"
}
storage = create_storage_provider("minio", config)

# Store content
key = await storage.store("state-id", b"content")

# Retrieve content
content = await storage.retrieve("state-id")

# Delete content
await storage.delete("state-id")

# List keys
keys = await storage.list(prefix="state-")

# Check existence
exists = await storage.exists("state-id")

# Health check
healthy = await storage.health_check()
```

### Cache Provider

```python
from app.infrastructure import cache_provider

# Cache a value
await cache_provider.set("key", {"data": "value"}, ttl=3600)

# Get a value
value = await cache_provider.get("key")

# Delete a value
await cache_provider.delete("key")

# Cache state metadata
await cache_provider.set_state_metadata("state-id", metadata)

# Get state metadata
metadata = await cache_provider.get_state_metadata("state-id")

# Invalidate state cache
await cache_provider.invalidate_state("state-id")

# Health check
healthy = await cache_provider.health_check()
```

## Global Instances

The module exports global instances for convenience:
- `db_provider`: Global DatabaseProvider instance
- `cache_provider`: Global CacheProvider instance
- `storage_provider`: Global storage provider instance (MinIO or S3)
- `get_storage_provider()`: Function to get or create storage provider

These instances are initialized with configuration from `app.core.config.settings` and environment variables (see `env.example`).

## Lifecycle Management

The infrastructure components are integrated with FastAPI's lifespan management in `app/main.py`:

- On startup: Health checks are performed for database and cache
- On shutdown: Connections are properly closed and resources cleaned up

## Testing

Unit tests are available in `tests/test_infrastructure.py` covering:
- Provider initialization
- Configuration validation
- Factory function
- Basic functionality

Run tests with:
```bash
pytest tests/test_infrastructure.py -v
```
