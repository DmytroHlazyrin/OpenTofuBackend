# Tests

This directory contains the test suite for OpenTofu HTTP Backend.

## Structure

```
tests/
├── conftest.py              # Shared fixtures and pytest configuration
├── test_api.py              # Integration tests for API endpoints
├── test_services.py         # Unit tests for service layer
├── test_repositories.py     # Unit tests for repository layer
└── test_infrastructure.py   # Unit tests for infrastructure providers
```

## Test Categories

### Unit Tests (marked with `@pytest.mark.unit`)
- Test individual components in isolation
- Minimal setup required
- Fast execution

**Files:**
- `test_infrastructure.py` - Infrastructure provider initialization tests

### Integration Tests (marked with `@pytest.mark.integration`)
- Use PostgreSQL test database (`opentofu_test`)
- Test complete workflows and API endpoints
- Require running services (PostgreSQL, Redis, MinIO)

**Files:**
- `test_api.py` - Full API endpoint tests
- `test_services.py` - Service layer tests with database
- `test_repositories.py` - Repository layer tests with PostgreSQL

## Running Tests

### All Tests
```bash
make test                    # Run all tests with coverage
```

### By Category
```bash
make test-unit              # Fast unit tests only
make test-integration       # Integration tests only
make test-quick             # Quick run without coverage
```

### Specific Tests
```bash
# Run specific file
uv run pytest tests/test_api.py -v

# Run specific test class
uv run pytest tests/test_api.py::TestStateEndpoints -v

# Run specific test method
uv run pytest tests/test_api.py::TestStateEndpoints::test_create_state_authorized -v
```

### With Options
```bash
# Stop at first failure
uv run pytest tests/ -x

# Verbose output
uv run pytest tests/ -vv

# Show print statements
uv run pytest tests/ -s

# Run only failed tests from last run
uv run pytest tests/ --lf

# Run tests matching pattern
uv run pytest tests/ -k "state"
```

## Fixtures

### Database Fixtures
- `test_engine` - Test database engine (PostgreSQL)
- `test_db_session` - Test database session
- `test_db_provider` - Test database provider

### User Fixtures
- `test_admin_user` - Admin user (username: test_admin, password: test_password)
- `test_regular_user` - Regular user (username: test_user, password: test_password)
- `test_readonly_user` - Readonly user (username: test_readonly, password: test_password)

### Auth Header Fixtures
- `admin_auth_headers` - Basic Auth headers for admin
- `user_auth_headers` - Basic Auth headers for user
- `readonly_auth_headers` - Basic Auth headers for readonly

### Data Fixtures
- `sample_state_content` - Sample OpenTofu state JSON
- `sample_lock_info` - Sample lock information

### API Fixtures
- `test_client` - FastAPI TestClient instance

## Test Database Setup

Integration tests use a separate test database:
- Database: `opentofu_test` (must be created manually)
- Connection: Same PostgreSQL instance as development  
- Schema: Tables recreated at session start
- Cleanup: Transaction rollback after each test
- Dependencies: FastAPI dependency overrides for database session

### Initial Setup

Create the test database once:

```bash
# Using docker compose
docker compose exec postgres createdb -U opentofu opentofu_test

# Or using psql
psql -U opentofu -h localhost -c "CREATE DATABASE opentofu_test;"
```

### How It Works

1. **Session scope**: Engine and schema created once per test session
2. **Test isolation**: Each test runs in a transaction that rolls back
3. **No cleanup needed**: Rollback ensures no data persists between tests
4. **Fast execution**: No database recreation overhead

## Coverage

Generate coverage report:
```bash
make test  # Generates HTML report in htmlcov/
```

View coverage:
```bash
open htmlcov/index.html  # macOS
xdg-open htmlcov/index.html  # Linux
```

## Writing Tests

### Unit Test Example
```python
import pytest

pytestmark = pytest.mark.unit  # Mark as unit test

class TestMyComponent:
    def test_something(self):
        """Test description."""
        assert True
```

### Integration Test Example
```python
import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration  # Mark as integration test

class TestMyEndpoint:
    def test_endpoint(self, test_client: TestClient, user_auth_headers):
        """Test endpoint with authentication."""
        response = test_client.get("/endpoint", headers=user_auth_headers)
        assert response.status_code == 200
```

### Async Test Example
```python
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.integration

class TestMyService:
    @pytest.mark.asyncio
    async def test_async_operation(self, test_db_session: AsyncSession):
        """Test async service operation."""
        result = await my_service.do_something(test_db_session)
        assert result is not None
```

## Best Practices

1. **Use descriptive test names**: `test_create_state_with_valid_data` not `test_1`
2. **One assertion per test**: Focus on testing one thing
3. **Use fixtures**: Don't repeat setup code
4. **Clean up**: Tests should not leave data behind
5. **Mark appropriately**: Use `@pytest.mark.unit` or `@pytest.mark.integration`
6. **Document**: Add docstrings to explain what test validates

## Troubleshooting

### Tests Fail to Connect to Database
```bash
# Make sure PostgreSQL is running
docker compose up -d postgres

# Check database exists
docker compose exec postgres psql -U opentofu -l
```

### Tests Are Slow
```bash
# Run only unit tests (fast)
make test-unit

# Or run specific test file
uv run pytest tests/test_repositories.py -v
```

### Import Errors
```bash
# Install test dependencies
make install

# Or manually
uv pip install -e ".[dev]"
```

### Fixture Not Found
Check that:
1. Fixture is defined in `conftest.py`
2. Test file imports are correct
3. Pytest can discover the fixture

## CI/CD Integration

Tests are designed to run in CI/CD pipelines:

```yaml
# Example GitHub Actions
- name: Run tests
  run: |
    docker compose up -d postgres redis minio
    sleep 5
    make test
```

## References

- [pytest documentation](https://docs.pytest.org/)
- [pytest-asyncio documentation](https://pytest-asyncio.readthedocs.io/)
- [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)

