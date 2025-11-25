"""State service for managing OpenTofu/Terraform state."""

import hashlib
import json
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StateNotFoundError, StorageError, ValidationError
from app.models.schemas import StateVersion as StateVersionSchema
from app.repositories.state_repository import StateRepository
from app.repositories.version_repository import VersionRepository
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)


class StateService:
    """Service for managing state operations with versioning."""

    def __init__(
        self,
        session: AsyncSession,
        storage_service: StorageService,
    ) -> None:
        """Initialize state service.

        Args:
            session: Database session
            storage_service: Storage service for state files
        """
        self.session = session
        self.storage_service = storage_service
        self.state_repository = StateRepository(session)
        self.version_repository = VersionRepository(session)
        self.logger = logging.getLogger(__name__)

    def _calculate_hash(self, content: bytes) -> str:
        """Calculate SHA256 hash of content.

        Args:
            content: Binary content to hash

        Returns:
            Hex digest of SHA256 hash
        """
        return hashlib.sha256(content).hexdigest()

    def _generate_storage_key(self, state_id: str, version: int | None = None) -> str:
        """Generate storage key for state file.

        Args:
            state_id: Unique state identifier
            version: Optional version number

        Returns:
            Storage key
        """
        if version is not None:
            return f"states/{state_id}/v{version}.tfstate"
        return f"states/{state_id}/current.tfstate"

    def _validate_state_content(self, content: dict[str, Any]) -> None:
        """Validate state content structure.

        Args:
            content: State content dictionary

        Raises:
            ValidationError: If content is invalid
        """
        # Basic validation - check for required fields
        if not isinstance(content, dict):
            raise ValidationError("State content must be a JSON object")

        # OpenTofu/Terraform states typically have these fields
        # but we'll be lenient and just check it's valid JSON
        self.logger.debug("State content validation passed")

    async def get_state(self, state_id: str) -> dict[str, Any]:
        """Get current state content.

        Args:
            state_id: Unique state identifier

        Returns:
            State content as dictionary

        Raises:
            StateNotFoundError: If state doesn't exist
            StorageError: If retrieval fails
        """
        self.logger.info(f"Getting state: {state_id}")

        # Get state record
        state_record = await self.state_repository.get_state_record(state_id)
        if not state_record:
            raise StateNotFoundError(state_id)

        # Retrieve content from storage
        try:
            content_bytes = await self.storage_service.retrieve_state(
                state_record.storage_key
            )
            content = json.loads(content_bytes.decode("utf-8"))

            self.logger.info(
                f"Successfully retrieved state {state_id} "
                f"(version {state_record.current_version})"
            )
            return content

        except Exception as e:
            self.logger.error(f"Failed to retrieve state {state_id}: {e}")
            raise StorageError(f"Failed to retrieve state: {e}") from e

    async def create_state(
        self,
        state_id: str,
        content: dict[str, Any],
        created_by: str | None = None,
    ) -> None:
        """Create a new state.

        Args:
            state_id: Unique state identifier
            content: State content dictionary
            created_by: User creating the state

        Raises:
            ValidationError: If state already exists or content is invalid
            StorageError: If storage operation fails
        """
        self.logger.info(f"Creating state: {state_id}")

        # Check if state already exists
        existing = await self.state_repository.get_state_record(state_id)
        if existing:
            raise ValidationError(f"State '{state_id}' already exists")

        # Validate content
        self._validate_state_content(content)

        # Serialize content
        content_json = json.dumps(content, indent=2)
        content_bytes = content_json.encode("utf-8")

        # Calculate hash and size
        content_hash = self._calculate_hash(content_bytes)
        size_bytes = len(content_bytes)

        # Generate storage key
        storage_key = self._generate_storage_key(state_id, version=1)

        try:
            # Store content
            actual_storage_key = await self.storage_service.store_state(
                storage_key,
                content_bytes,
            )

            # Create state record
            await self.state_repository.create_state_record(
                state_id=state_id,
                storage_key=actual_storage_key,
                content_hash=content_hash,
                size_bytes=size_bytes,
                current_version=1,
            )

            # Create version record
            await self.version_repository.create_version(
                state_id=state_id,
                version=1,
                storage_key=actual_storage_key,
                content_hash=content_hash,
                size_bytes=size_bytes,
                created_by=created_by,
            )

            await self.session.commit()

            self.logger.info(
                f"Successfully created state {state_id} "
                f"(hash: {content_hash[:8]}..., size: {size_bytes} bytes)"
            )

        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Failed to create state {state_id}: {e}")
            try:
                await self.storage_service.delete_state(storage_key)
            except Exception:
                pass
            raise StorageError(f"Failed to create state: {e}") from e

    async def update_state(
        self,
        state_id: str,
        content: dict[str, Any],
        lock_id: str | None = None,
        created_by: str | None = None,
    ) -> None:
        """Update existing state with versioning.

        Args:
            state_id: Unique state identifier
            content: New state content dictionary
            lock_id: Optional lock ID for verification
            created_by: User updating the state

        Raises:
            StateNotFoundError: If state doesn't exist
            ValidationError: If content is invalid
            StorageError: If storage operation fails
        """
        self.logger.info(f"Updating state: {state_id}")

        # Get existing state
        state_record = await self.state_repository.get_state_record(state_id)
        if not state_record:
            raise StateNotFoundError(state_id)

        # Validate content
        self._validate_state_content(content)

        # Serialize content
        content_json = json.dumps(content, indent=2)
        content_bytes = content_json.encode("utf-8")

        # Calculate hash and size
        content_hash = self._calculate_hash(content_bytes)
        size_bytes = len(content_bytes)

        # Check if content has actually changed
        if content_hash == state_record.content_hash:
            self.logger.info(f"State {state_id} content unchanged, skipping update")
            return

        # Increment version
        new_version = state_record.current_version + 1

        # Generate storage key for new version
        storage_key = self._generate_storage_key(state_id, version=new_version)

        try:
            # Store new version
            actual_storage_key = await self.storage_service.store_state(
                storage_key,
                content_bytes,
            )

            # Update state record
            await self.state_repository.update_state_record(
                state_id=state_id,
                storage_key=actual_storage_key,
                content_hash=content_hash,
                size_bytes=size_bytes,
                current_version=new_version,
            )

            # Create version record
            await self.version_repository.create_version(
                state_id=state_id,
                version=new_version,
                storage_key=actual_storage_key,
                content_hash=content_hash,
                size_bytes=size_bytes,
                created_by=created_by,
            )

            await self.session.commit()

            self.logger.info(
                f"Successfully updated state {state_id} to version {new_version} "
                f"(hash: {content_hash[:8]}..., size: {size_bytes} bytes)"
            )

        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Failed to update state {state_id}: {e}")
            try:
                await self.storage_service.delete_state(storage_key)
            except Exception:
                pass
            raise StorageError(f"Failed to update state: {e}") from e

    async def delete_state(self, state_id: str) -> None:
        """Delete a state and all its versions.

        Args:
            state_id: Unique state identifier

        Raises:
            StateNotFoundError: If state doesn't exist
            StorageError: If deletion fails
        """
        self.logger.info(f"Deleting state: {state_id}")

        # Get state record
        state_record = await self.state_repository.get_state_record(state_id)
        if not state_record:
            raise StateNotFoundError(state_id)

        # Get all versions
        versions = await self.version_repository.get_version_history(state_id)

        try:
            # Delete all version files from storage
            for version in versions:
                try:
                    await self.storage_service.delete_state(version.storage_key)
                except Exception as e:
                    self.logger.warning(
                        f"Failed to delete version {version.version} from storage: {e}"
                    )

            # Delete current state file from storage
            try:
                await self.storage_service.delete_state(state_record.storage_key)
            except Exception as e:
                self.logger.warning(f"Failed to delete current state from storage: {e}")

            # Delete state record (cascade will delete versions and locks)
            await self.state_repository.delete_state_record(state_id)
            await self.session.commit()

            self.logger.info(f"Successfully deleted state {state_id}")

        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Failed to delete state {state_id}: {e}")
            raise StorageError(f"Failed to delete state: {e}") from e

    async def get_versions(
        self,
        state_id: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[StateVersionSchema]:
        """Get version history for a state.

        Args:
            state_id: Unique state identifier
            limit: Maximum number of versions to return
            offset: Number of versions to skip

        Returns:
            List of state versions

        Raises:
            StateNotFoundError: If state doesn't exist
        """
        self.logger.info(f"Getting versions for state: {state_id}")

        # Check if state exists
        state_exists = await self.state_repository.state_exists(state_id)
        if not state_exists:
            raise StateNotFoundError(state_id)

        # Get versions
        versions = await self.version_repository.get_version_history(
            state_id,
            limit=limit,
            offset=offset,
        )

        # Convert to schema
        return [
            StateVersionSchema(
                version=v.version,
                created_at=v.created_at,
                created_by=v.created_by,
                content_hash=v.content_hash,
                size_bytes=v.size_bytes,
            )
            for v in versions
        ]

    async def rollback_to_version(
        self,
        state_id: str,
        version: int,
        created_by: str | None = None,
    ) -> None:
        """Rollback state to a specific version.

        Args:
            state_id: Unique state identifier
            version: Version number to rollback to
            created_by: User performing the rollback

        Raises:
            StateNotFoundError: If state or version doesn't exist
            StorageError: If rollback fails
        """
        self.logger.info(f"Rolling back state {state_id} to version {version}")

        # Get state record
        state_record = await self.state_repository.get_state_record(state_id)
        if not state_record:
            raise StateNotFoundError(state_id)

        # Get target version
        target_version = await self.version_repository.get_version(state_id, version)
        if not target_version:
            raise StateNotFoundError(f"Version {version} of state '{state_id}'")

        try:
            # Retrieve content from target version
            content_bytes = await self.storage_service.retrieve_state(
                target_version.storage_key
            )

            # Create new version with rolled back content
            new_version = state_record.current_version + 1
            storage_key = self._generate_storage_key(state_id, version=new_version)

            # Store as new version
            actual_storage_key = await self.storage_service.store_state(
                storage_key,
                content_bytes,
            )

            # Update state record
            await self.state_repository.update_state_record(
                state_id=state_id,
                storage_key=actual_storage_key,
                content_hash=target_version.content_hash,
                size_bytes=target_version.size_bytes,
                current_version=new_version,
            )

            # Create version record
            await self.version_repository.create_version(
                state_id=state_id,
                version=new_version,
                storage_key=actual_storage_key,
                content_hash=target_version.content_hash,
                size_bytes=target_version.size_bytes,
                created_by=created_by,
            )

            await self.session.commit()

            self.logger.info(
                f"Successfully rolled back state {state_id} "
                f"from version {state_record.current_version} to {version} "
                f"(new version: {new_version})"
            )

        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Failed to rollback state {state_id}: {e}")
            raise StorageError(f"Failed to rollback state: {e}") from e

    async def state_exists(self, state_id: str) -> bool:
        """Check if a state exists.

        Args:
            state_id: Unique state identifier

        Returns:
            True if state exists, False otherwise
        """
        return await self.state_repository.state_exists(state_id)
