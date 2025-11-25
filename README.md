# OpenTofu HTTP Backend

A production-ready HTTP backend for OpenTofu/Terraform with state management, locking, versioning, and cloud storage integration.

## Features

- ✅ Full OpenTofu HTTP Backend specification compliance
- 🔒 State locking with automatic expiration and cleanup
- 📦 Version control and rollback capabilities
- ☁️ Cloud storage support (MinIO, AWS S3)
- 🔐 Role-Based Access Control (RBAC) with Basic Auth
- 👥 User management via CLI
- 📊 Comprehensive observability (Prometheus, Jaeger, Grafana)
- 🚀 Async architecture for high performance
- 🐳 Docker and Kubernetes ready
- 📝 Full audit logging

## Quick Start

### Prerequisites

- Python 3.12+
- Docker and Docker Compose
- uv (Python package manager)

### Installation

1. Clone the repository:
```bash
git clone git@github.com:DmytroHlazyrin/OpenTofuBackend.git
cd OpenTofuBackend
```

2. Install dependencies:
```bash
make install
```

3. Start development environment:
```bash
make dev
```

This will:
- Start PostgreSQL, MinIO, Redis, Jaeger, Prometheus, and Grafana
- Run database migrations
- Start the application with hot reload

4. Create initial users:
```bash
make seed
```

This creates three default users:
- `admin` / `admin` (admin role)
- `user` / `user` (user role)
- `readonly` / `readonly` (readonly role)

### Available Commands

```bash
make help          # Show all available commands
make dev           # Start development environment
make test          # Run tests
make lint          # Run linting checks
make format        # Format code
make migrate       # Run database migrations
make seed          # Create default users
make logs          # Show application logs
make down          # Stop all services
make clean         # Clean up containers and volumes

# User management
make user-create USERNAME=name PASSWORD=pass ROLE=user
make user-list
make user-delete USERNAME=name FORCE=true
make user-change-password USERNAME=name PASSWORD=newpass
make user-change-role USERNAME=name ROLE=admin
make user-toggle USERNAME=name

# Health check
make health
```

## Configuration

Copy `env.example` to `.env` and configure:

```bash
cp env.example .env
```

Key configuration options:
- `DATABASE_URL`: PostgreSQL connection string
- `STORAGE_TYPE`: Storage backend (`minio` or `s3`)
- `MINIO_*`: MinIO configuration
- `S3_*`: AWS S3 configuration
- `AUTH_TYPE`: Authentication method (`basic`, `bearer`, `mtls`)
- `LOG_LEVEL`: Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`)
- `DB_POOL_SIZE` / `DB_MAX_OVERFLOW`: Database connection pool
- `REDIS_MAX_CONNECTIONS`: Redis connection pool

See `env.example` for complete configuration reference.

## Project Structure

```
app/
├── api/              # API endpoints, middleware, and dependencies
├── cli/              # CLI commands (user management, health)
├── core/             # Core configuration and utilities
├── infrastructure/   # Database, cache, storage providers
├── models/           # Database and Pydantic models
├── repositories/     # Data access layer
└── services/         # Business logic layer

alembic/              # Database migrations
examples/             # OpenTofu usage examples
grafana/              # Grafana dashboards
tests/                # Test suite
```

## User Management

### CLI

```bash
# Create user
docker compose exec app python manage.py users create <username> <password> --role <admin|user|readonly>

# List users
docker compose exec app python manage.py users list

# Delete user
docker compose exec app python manage.py users delete <username> --force

# Change password
docker compose exec app python manage.py users change-password <username> <new_password>

# Change role
docker compose exec app python manage.py users change-role <username> <new_role>

# Toggle active/inactive
docker compose exec app python manage.py users toggle-active <username>
```

See [CLI.md](CLI.md) for detailed CLI documentation.

### Roles & Permissions

- **Admin**: Full access (state operations + admin operations + user management)
- **User**: Standard state operations (read, write, delete, lock, unlock)
- **Readonly**: Read-only access to states

See [RBAC.md](RBAC.md) for detailed RBAC documentation.

## Usage with OpenTofu

### Configuration

```hcl
terraform {
  backend "http" {
    # Configuration via environment variables (recommended)
  }
}
```

Set environment variables:

```bash
export TF_HTTP_ADDRESS="http://localhost:8000/my-project"
export TF_HTTP_LOCK_ADDRESS="http://localhost:8000/my-project/lock"
export TF_HTTP_UNLOCK_ADDRESS="http://localhost:8000/my-project/unlock"
export TF_HTTP_USERNAME="user"
export TF_HTTP_PASSWORD="user"
```

Then run:

```bash
tofu init
tofu plan
tofu apply
```

See [examples/README.md](examples/README.md) for working examples.

## Development

### Technology Stack

- **FastAPI** - Web framework
- **SQLAlchemy** with asyncpg - Database ORM
- **Alembic** - Database migrations
- **Redis** - Caching layer
- **MinIO/S3** - Object storage
- **OpenTelemetry** - Observability
- **Passlib** - Password hashing
- **Ruff** - Linting and formatting

### Running Tests

```bash
# Run all tests (with coverage)
make test

# Run unit tests only (fast, SQLite in-memory)
make test-unit

# Run integration tests only (slower, requires services)
make test-integration

# Run quick tests without coverage
make test-quick

# Run specific test file
uv run pytest tests/test_api.py -v

# Run specific test class
uv run pytest tests/test_api.py::TestStateEndpoints -v

# Run specific test
uv run pytest tests/test_api.py::TestStateEndpoints::test_create_state_authorized -v

# Run with verbose output
uv run pytest tests/ -vv

# Run and stop at first failure
uv run pytest tests/ -x
```

### Test Structure

- `tests/conftest.py` - Shared fixtures (database, users, auth headers)
- `tests/test_api.py` - Integration tests for API endpoints
- `tests/test_services.py` - Integration tests for service layer
- `tests/test_repositories.py` - Integration tests for repository layer (PostgreSQL)
- `tests/test_infrastructure.py` - Unit tests for infrastructure providers

## Monitoring & Observability

Access monitoring tools:

| Service | URL | Credentials | Description |
|---------|-----|-------------|-------------|
| Application | http://localhost:8000 | - | Main API |
| API Documentation | http://localhost:8000/docs | - | Swagger UI |
| Grafana | http://localhost:3000 | `admin` / `admin` | Metrics dashboards |
| Prometheus | http://localhost:9090 | - | Metrics storage |
| Jaeger UI | http://localhost:16686 | - | Distributed tracing |
| MinIO Console | http://localhost:9001 | `minioadmin` / `minioadmin` | Object storage UI |

See [OBSERVABILITY.md](OBSERVABILITY.md) for detailed observability documentation.

## API Endpoints

### State Management

- `GET /{state_id}` - Get state
- `POST /{state_id}` - Create/update state
- `DELETE /{state_id}` - Delete state
- `LOCK /{state_id}/lock` - Lock state
- `UNLOCK /{state_id}/unlock` - Unlock state

### Admin Operations

- `GET /admin/{state_id}/versions` - List state versions
- `POST /admin/{state_id}/rollback/{version}` - Rollback to version
- `POST /admin/backup` - Create backup
- `GET /admin/backups` - List backups
- `POST /admin/restore` - Restore backup
- `POST /{state_id}/force-unlock` - Force unlock state

### Health & Metrics

- `GET /health` - Health check
- `GET /ready` - Readiness check
- `GET /metrics` - Prometheus metrics

## Production Deployment

### Security Recommendations

1. **Use HTTPS only** - Never use HTTP in production
2. **Strong passwords** - Minimum 12 characters, mixed case, symbols
3. **Environment variables** - Never hardcode credentials
4. **Regular backups** - Configure automatic backup schedule
5. **Monitor logs** - Review audit logs regularly
6. **Update dependencies** - Keep packages up to date

### Environment Variables

Production `.env` example:

```bash
# Application
DEBUG=false
LOG_LEVEL=INFO

# Database (use managed service in production)
DATABASE_URL=postgresql+asyncpg://user:password@db.example.com:5432/opentofu
DB_POOL_SIZE=20
DB_MAX_OVERFLOW=40

# Storage (use AWS S3 in production)
STORAGE_TYPE=s3
S3_BUCKET=terraform-states-production
S3_REGION=us-east-1
S3_USE_IAM_ROLE=true

# Authentication
AUTH_TYPE=basic  # or mtls for enhanced security

# Observability
SENTRY_DSN=https://your-dsn@sentry.io/project-id
```

## Documentation

- [CLI Documentation](CLI.md) - Command-line interface guide
- [RBAC Documentation](RBAC.md) - Role-based access control
- [Observability Guide](OBSERVABILITY.md) - Monitoring and tracing
- [Examples](examples/README.md) - OpenTofu usage examples
- [Infrastructure Layer](app/infrastructure/README.md) - Technical architecture

## Roadmap

Future improvements and features planned for development:

### Infrastructure & Deployment

- 🔄 **Nginx Integration**
  - Reverse proxy configuration
  - SSL/TLS termination
  - Load balancing for horizontal scaling
  - Static file serving
  - Rate limiting and DDoS protection

- ⚙️ **Celery & Celery Beat**
  - Background task processing
  - Scheduled tasks (backup automation, cleanup jobs)
  - Async state version cleanup
  - Email notifications for critical events
  - Long-running operations offloading

- ☸️ **Kubernetes Deployment**
  - Helm charts for easy deployment
  - Auto-scaling based on load
  - Rolling updates and rollbacks
  - Health probes and readiness checks
  - ConfigMaps and Secrets management
  - Ingress configuration

- 🐳 **Advanced Docker Setup**
  - Multi-stage Dockerfile optimization
  - Separate dev/staging/prod images
  - Security scanning integration
  - Non-root user execution
  - Layer caching optimization
  - Docker Compose profiles for different environments

### Observability & Monitoring

- 📊 **Enhanced Metrics**
  - Business metrics (state operations per user/project)
  - SLO/SLI tracking
  - Alert rules for Prometheus
  - Custom Grafana dashboards

### Security

- 🔐 **Additional Auth Methods**
  - OAuth2/OIDC integration
  - API key authentication
  - JWT tokens
  - Multi-factor authentication (MFA)

- 🛡️ **Security Enhancements**
  - WAF integration
  - Secret rotation
  - Encryption at rest
  - Audit log retention policies

### Performance

- ⚡ **Optimization**
  - State compression
  - CDN integration for large states
  - Database query optimization
  - Connection pooling tuning
  - Caching strategy improvements

### Features

- 📦 **State Management**
  - State import/export
  - Cross-region replication
  - State comparison tools
  - Bulk operations API

- 🔍 **Search & Discovery**
  - Full-text search for states
  - Tags and metadata
  - State dependency graph
  - Usage analytics

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request
