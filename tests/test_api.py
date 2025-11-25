"""Integration tests for API endpoints."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration  # Mark all tests as integration tests


class TestHealthEndpoints:
    """Tests for health check endpoints."""

    def test_health_check(self, test_client: TestClient):
        """Test health check endpoint."""
        response = test_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "components" in data
        assert "database" in data["components"]
        assert "cache" in data["components"]

    def test_ready_check(self, test_client: TestClient):
        """Test readiness check endpoint."""
        response = test_client.get("/ready")
        assert response.status_code == 200
        data = response.json()
        assert "database" in data or "status" in data


class TestStateEndpoints:
    """Tests for state management endpoints."""

    def test_create_state_unauthorized(self, test_client: TestClient, sample_state_content):
        """Test creating state without auth returns 401."""
        response = test_client.post("/test-state", json=sample_state_content)
        assert response.status_code == 401

    def test_create_state_authorized(
        self, test_client: TestClient, user_auth_headers, sample_state_content
    ):
        """Test creating state with auth succeeds."""
        response = test_client.post(
            "/test-state-create", json=sample_state_content, headers=user_auth_headers
        )
        assert response.status_code == 200

    def test_get_state_not_found(self, test_client: TestClient, user_auth_headers):
        """Test getting non-existent state returns 404."""
        response = test_client.get("/nonexistent-state", headers=user_auth_headers)
        assert response.status_code == 404

    def test_state_lifecycle(
        self, test_client: TestClient, user_auth_headers, sample_state_content
    ):
        """Test complete state lifecycle: create, get, update, delete."""
        state_id = "test-lifecycle-state"

        # Create state
        response = test_client.post(
            f"/{state_id}", json=sample_state_content, headers=user_auth_headers
        )
        assert response.status_code == 200

        # Get state
        response = test_client.get(f"/{state_id}", headers=user_auth_headers)
        assert response.status_code == 200
        assert response.json()["version"] == 4

        # Update state
        updated_content = {**sample_state_content, "serial": 2}
        response = test_client.post(
            f"/{state_id}", json=updated_content, headers=user_auth_headers
        )
        assert response.status_code == 200

        # Delete state
        response = test_client.delete(f"/{state_id}", headers=user_auth_headers)
        assert response.status_code == 200

        # Verify deleted
        response = test_client.get(f"/{state_id}", headers=user_auth_headers)
        assert response.status_code == 404


class TestLockEndpoints:
    """Tests for state locking endpoints."""

    def test_lock_state_unauthorized(self, test_client: TestClient, sample_lock_info):
        """Test locking state without auth returns 401."""
        response = test_client.request(
            "LOCK", "/test-state/lock", json=sample_lock_info
        )
        assert response.status_code == 401

    def test_lock_unlock_cycle(
        self,
        test_client: TestClient,
        user_auth_headers,
        sample_state_content,
        sample_lock_info,
    ):
        """Test lock and unlock cycle."""
        state_id = "test-lock-state"

        # Create state first
        test_client.post(
            f"/{state_id}", json=sample_state_content, headers=user_auth_headers
        )

        # Lock state
        response = test_client.request(
            "LOCK", f"/{state_id}/lock", json=sample_lock_info, headers=user_auth_headers
        )
        assert response.status_code == 200
        lock_data = response.json()
        assert lock_data["ID"] == sample_lock_info["ID"]

        # Try to lock again - should fail
        response = test_client.request(
            "LOCK", f"/{state_id}/lock", json=sample_lock_info, headers=user_auth_headers
        )
        assert response.status_code == 423  # Locked

        # Unlock state
        unlock_body = {"ID": sample_lock_info["ID"]}
        response = test_client.request(
            "UNLOCK", f"/{state_id}/unlock", json=unlock_body, headers=user_auth_headers
        )
        assert response.status_code == 200

        # Cleanup
        test_client.delete(f"/{state_id}", headers=user_auth_headers)


class TestRBACEndpoints:
    """Tests for RBAC enforcement."""

    def test_readonly_cannot_create_state(
        self, test_client: TestClient, readonly_auth_headers, sample_state_content
    ):
        """Test readonly user cannot create state."""
        response = test_client.post(
            "/test-readonly-state", json=sample_state_content, headers=readonly_auth_headers
        )
        assert response.status_code == 403

    def test_readonly_can_read_state(
        self,
        test_client: TestClient,
        user_auth_headers,
        readonly_auth_headers,
        sample_state_content,
    ):
        """Test readonly user can read state."""
        state_id = "test-readonly-read"

        # Create state as user
        test_client.post(f"/{state_id}", json=sample_state_content, headers=user_auth_headers)

        # Read as readonly
        response = test_client.get(f"/{state_id}", headers=readonly_auth_headers)
        assert response.status_code == 200

        # Cleanup
        test_client.delete(f"/{state_id}", headers=user_auth_headers)

    def test_user_cannot_force_unlock(
        self,
        test_client: TestClient,
        user_auth_headers,
        sample_state_content,
        sample_lock_info,
    ):
        """Test regular user cannot force unlock."""
        state_id = "test-force-unlock"

        # Create and lock state
        test_client.post(f"/{state_id}", json=sample_state_content, headers=user_auth_headers)
        test_client.request(
            "LOCK", f"/{state_id}/lock", json=sample_lock_info, headers=user_auth_headers
        )

        # Try to force unlock as user
        response = test_client.post(f"/{state_id}/force-unlock", headers=user_auth_headers)
        assert response.status_code == 403

        # Cleanup
        unlock_body = {"ID": sample_lock_info["ID"]}
        test_client.request(
            "UNLOCK", f"/{state_id}/unlock", json=unlock_body, headers=user_auth_headers
        )
        test_client.delete(f"/{state_id}", headers=user_auth_headers)

    def test_admin_can_force_unlock(
        self,
        test_client: TestClient,
        user_auth_headers,
        admin_auth_headers,
        sample_state_content,
        sample_lock_info,
    ):
        """Test admin can force unlock."""
        state_id = "test-admin-force-unlock"

        # Create and lock state as user
        test_client.post(f"/{state_id}", json=sample_state_content, headers=user_auth_headers)
        test_client.request(
            "LOCK", f"/{state_id}/lock", json=sample_lock_info, headers=user_auth_headers
        )

        # Force unlock as admin
        response = test_client.post(f"/{state_id}/force-unlock", headers=admin_auth_headers)
        assert response.status_code == 200

        # Cleanup
        test_client.delete(f"/{state_id}", headers=admin_auth_headers)


class TestAdminEndpoints:
    """Tests for admin endpoints."""

    def test_get_versions_as_user(
        self,
        test_client: TestClient,
        user_auth_headers,
        sample_state_content,
    ):
        """Test user can get state versions."""
        state_id = "test-versions"

        # Create state
        test_client.post(f"/{state_id}", json=sample_state_content, headers=user_auth_headers)

        # Get versions
        response = test_client.get(f"/admin/{state_id}/versions", headers=user_auth_headers)
        assert response.status_code == 200
        versions = response.json()
        assert len(versions) >= 1

        # Cleanup
        test_client.delete(f"/{state_id}", headers=user_auth_headers)

    def test_user_cannot_rollback(
        self,
        test_client: TestClient,
        user_auth_headers,
        sample_state_content,
    ):
        """Test user cannot rollback state."""
        state_id = "test-rollback"

        # Create state
        test_client.post(f"/{state_id}", json=sample_state_content, headers=user_auth_headers)

        # Try to rollback
        response = test_client.post(
            f"/admin/{state_id}/rollback/1", headers=user_auth_headers
        )
        assert response.status_code == 403

        # Cleanup
        test_client.delete(f"/{state_id}", headers=user_auth_headers)

    def test_admin_can_create_backup(self, test_client: TestClient, admin_auth_headers):
        """Test admin can create backup."""
        response = test_client.post("/admin/backup", headers=admin_auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert "backup_key" in data

    def test_user_cannot_create_backup(self, test_client: TestClient, user_auth_headers):
        """Test user cannot create backup."""
        response = test_client.post("/admin/backup", headers=user_auth_headers)
        assert response.status_code == 403

