.PHONY: help dev test lint format migrate migration seed clean down logs install rebuild shell db-shell health run-local alembic-local

# Default target
help:
	@echo "OpenTofu HTTP Backend - Development Commands"
	@echo ""
	@echo "Available commands:"
	@echo "  make install      - Install dependencies using uv"
	@echo "  make dev          - Start all services and run the application"
	@echo "  make run-local    - Run application locally without Docker"
	@echo "  make test         - Run tests"
	@echo "  make lint         - Run linting checks"
	@echo "  make format       - Format code"
	@echo "  make migrate      - Run database migrations"
	@echo "  make migration    - Create new migration"
	@echo "  make seed         - Seed database with test data"
	@echo "  make logs         - Show application logs"
	@echo "  make down         - Stop all services"
	@echo "  make clean        - Clean up containers, volumes, and cache"
	@echo "  make rebuild      - Rebuild Docker containers"
	@echo "  make shell        - Open shell in app container"
	@echo "  make db-shell     - Open PostgreSQL shell"
	@echo "  make health       - Check service health"
	@echo "  make alembic-local ARGS='...' - Run alembic commands locally"

# Install dependencies
install:
	@echo "Installing dependencies..."
	uv sync --all-extras

# Start development environment
dev:
	@echo "Starting development environment..."
	docker compose up -d postgres redis minio jaeger prometheus grafana
	@echo "Waiting for services to be ready..."
	@sleep 10
	@echo "Running database migrations..."
	@make migrate
	@echo "Starting application..."
	docker compose up app

# Run all tests
test:
	@echo "Running all tests..."
	docker compose up -d postgres redis minio
	@sleep 5
	uv run pytest tests/ -v --cov=app --cov-report=term-missing --cov-report=html

# Run unit tests only (fast, minimal setup)
test-unit:
	@echo "Running unit tests (fast)..."
	uv run pytest tests/test_infrastructure.py -v

# Run integration tests only (slower, requires services)
test-integration:
	@echo "Running integration tests (slower)..."
	docker compose up -d postgres redis minio
	@sleep 5
	uv run pytest tests/ -v -m integration

# Run quick tests without coverage
test-quick:
	@echo "Running quick tests..."
	uv run pytest tests/ -v -x

# Run linting
lint:
	@echo "Running linting checks..."
	uv run ruff check app/ tests/
	uv run mypy app/

# Format code
format:
	@echo "Formatting code..."
	uv run ruff format app/ tests/
	uv run ruff check --fix app/ tests/

# Run database migrations
migrate:
	@echo "Running database migrations..."
	docker compose exec -T app uv run alembic upgrade head || \
	docker compose run --rm app uv run alembic upgrade head

# Create new migration
migration:
	@read -p "Enter migration message: " msg; \
	docker compose exec app uv run alembic revision --autogenerate -m "$$msg"

# Seed database with test data
# User management commands
user-create:
	@if [ -z "$(USERNAME)" ] || [ -z "$(PASSWORD)" ]; then \
		echo "Usage: make user-create USERNAME=username PASSWORD=password [ROLE=user|admin|readonly]"; \
		exit 1; \
	fi
	@docker compose exec app python manage.py users create $(USERNAME) $(PASSWORD) --role $(or $(ROLE),user)

user-list:
	@docker compose exec app python manage.py users list

user-delete:
	@if [ -z "$(USERNAME)" ]; then \
		echo "Usage: make user-delete USERNAME=username [FORCE=true]"; \
		exit 1; \
	fi
	@if [ "$(FORCE)" = "true" ]; then \
		docker compose exec app python manage.py users delete $(USERNAME) --force; \
	else \
		docker compose exec app python manage.py users delete $(USERNAME); \
	fi

user-change-password:
	@if [ -z "$(USERNAME)" ] || [ -z "$(PASSWORD)" ]; then \
		echo "Usage: make user-change-password USERNAME=username PASSWORD=new_password"; \
		exit 1; \
	fi
	@docker compose exec app python manage.py users change-password $(USERNAME) $(PASSWORD)

user-change-role:
	@if [ -z "$(USERNAME)" ] || [ -z "$(ROLE)" ]; then \
		echo "Usage: make user-change-role USERNAME=username ROLE=admin|user|readonly"; \
		exit 1; \
	fi
	@docker compose exec app python manage.py users change-role $(USERNAME) $(ROLE)

user-toggle:
	@if [ -z "$(USERNAME)" ]; then \
		echo "Usage: make user-toggle USERNAME=username"; \
		exit 1; \
	fi
	@docker compose exec app python manage.py users toggle-active $(USERNAME)

# Health check
health:
	@docker compose exec app python manage.py health

# Show logs
logs:
	docker compose logs -f app

# Stop all services
down:
	@echo "Stopping all services..."
	docker compose down

# Clean up everything
clean:
	@echo "Cleaning up containers, volumes, and cache..."
	docker compose down -v
	rm -rf .pytest_cache
	rm -rf .ruff_cache
	rm -rf htmlcov
	rm -rf .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete

# Rebuild containers
rebuild:
	@echo "Rebuilding containers..."
	docker compose build --no-cache

# Run shell in app container
shell:
	docker compose exec app /bin/bash

# Run database shell
db-shell:
	docker compose exec postgres psql -U opentofu -d opentofu_backend

# Check service health
health:
	@echo "Checking service health..."
	@curl -s http://localhost:8000/health | jq . || echo "App not responding"
	@curl -s http://localhost:9090/-/healthy && echo "Prometheus: OK" || echo "Prometheus: FAIL"
	@curl -s http://localhost:3000/api/health && echo "Grafana: OK" || echo "Grafana: FAIL"

# Run application locally (without Docker)
run-local:
	@echo "Running application locally..."
	uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Run alembic commands locally
alembic-local:
	uv run alembic $(ARGS)

# Example: make alembic-local ARGS="revision --autogenerate -m 'my migration'"
