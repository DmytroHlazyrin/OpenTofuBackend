"""Backup service for database backup and restore operations."""

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import StorageError, ValidationError
from app.infrastructure.storage import AbstractStorageProvider

logger = logging.getLogger(__name__)


class BackupService:
    """Service for managing database backups."""

    def __init__(
        self,
        session: AsyncSession,
        storage_provider: AbstractStorageProvider,
        backup_prefix: str = "backups/",
        retention_days: int = 30,
    ) -> None:
        """Initialize backup service.

        Args:
            session: Database session
            storage_provider: Storage backend for backups
            backup_prefix: Prefix for backup storage keys
            retention_days: Number of days to retain backups
        """
        self.session = session
        self.storage_provider = storage_provider
        self.backup_prefix = backup_prefix
        self.retention_days = retention_days
        self.logger = logging.getLogger(__name__)

    def _generate_backup_key(self, backup_type: str = "scheduled") -> str:
        """Generate backup storage key.

        Args:
            backup_type: Type of backup (scheduled, manual, emergency)

        Returns:
            Storage key for backup
        """
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        return f"{self.backup_prefix}{backup_type}_{timestamp}.json"

    def _calculate_checksum(self, data: bytes) -> str:
        """Calculate SHA256 checksum of data.

        Args:
            data: Data to checksum

        Returns:
            Hex digest of SHA256 hash
        """
        return hashlib.sha256(data).hexdigest()

    async def _export_table_data(self, table_name: str) -> list[dict[str, Any]]:
        """Export data from a table.

        Args:
            table_name: Name of table to export

        Returns:
            List of rows as dictionaries
        """
        query = text(f"SELECT * FROM {table_name}")
        result = await self.session.execute(query)
        rows = result.fetchall()

        columns = result.keys()
        return [dict(zip(columns, row, strict=True)) for row in rows]

    def _process_row_for_insert(self, row: dict[str, Any]) -> dict[str, Any]:
        """Process row data before insert, converting datetime strings to objects.

        Args:
            row: Row data dictionary

        Returns:
            Processed row with datetime objects
        """
        import json

        processed = {}
        for key, value in row.items():
            # Convert datetime strings to datetime objects
            if isinstance(value, str) and (
                key.endswith("_at")
                or key in ["Created", "created", "updated", "expires_at"]
            ):
                try:
                    # Try to parse ISO format datetime string
                    if "+" in value or value.endswith("Z"):
                        processed[key] = datetime.fromisoformat(
                            value.replace("Z", "+00:00")
                        )
                    else:
                        processed[key] = value
                except (ValueError, AttributeError):
                    processed[key] = value
            # Convert dict to JSON string for JSONB columns
            elif isinstance(value, dict) and key in ["details", "info", "metadata"]:
                processed[key] = json.dumps(value)
            else:
                processed[key] = value
        return processed

    async def _import_table_data(
        self,
        table_name: str,
        data: list[dict[str, Any]],
    ) -> None:
        """Import data into a table.

        Args:
            table_name: Name of table to import into
            data: List of rows as dictionaries
        """
        if not data:
            return

        # Build insert statement
        columns = list(data[0].keys())
        placeholders = ", ".join([f":{col}" for col in columns])
        column_names = ", ".join(columns)

        query = text(
            f"INSERT INTO {table_name} ({column_names}) VALUES ({placeholders})"
        )

        # Insert data in batches
        batch_size = 100
        for i in range(0, len(data), batch_size):
            batch = data[i : i + batch_size]
            for row in batch:
                # Convert datetime strings back to datetime objects
                processed_row = self._process_row_for_insert(row)
                await self.session.execute(query, processed_row)

    async def create_backup(
        self,
        backup_type: str = "scheduled",
        tables: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a database backup.

        Args:
            backup_type: Type of backup (scheduled, manual, emergency)
            tables: List of tables to backup (None for all)

        Returns:
            Backup metadata

        Raises:
            StorageError: If backup fails
        """
        self.logger.info(f"Creating {backup_type} backup")

        # Default tables to backup
        if tables is None:
            tables = ["states", "state_versions", "locks", "audit_logs"]

        backup_data: dict[str, Any] = {
            "metadata": {
                "backup_type": backup_type,
                "created_at": datetime.now(UTC).isoformat(),
                "tables": tables,
            },
            "data": {},
        }

        try:
            # Export each table
            for table_name in tables:
                self.logger.info(f"Exporting table: {table_name}")
                table_data = await self._export_table_data(table_name)
                backup_data["data"][table_name] = table_data
                self.logger.info(f"Exported {len(table_data)} rows from {table_name}")

            # Serialize backup data
            backup_json = json.dumps(backup_data, default=str)
            backup_bytes = backup_json.encode("utf-8")

            # Calculate checksum
            checksum = self._calculate_checksum(backup_bytes)
            backup_data["metadata"]["checksum"] = checksum
            backup_data["metadata"]["size_bytes"] = len(backup_bytes)

            # Re-serialize with checksum
            backup_json = json.dumps(backup_data, default=str)
            backup_bytes = backup_json.encode("utf-8")

            # Store backup
            backup_key = self._generate_backup_key(backup_type)
            storage_key = await self.storage_provider.store(backup_key, backup_bytes)

            self.logger.info(
                f"Successfully created backup: {storage_key} "
                f"({len(backup_bytes)} bytes)"
            )

            return {
                "backup_key": storage_key,
                "backup_type": backup_type,
                "created_at": backup_data["metadata"]["created_at"],
                "checksum": checksum,
                "size_bytes": len(backup_bytes),
                "tables": tables,
            }

        except Exception as e:
            self.logger.error(f"Failed to create backup: {e}")
            raise StorageError(f"Failed to create backup: {e}") from e

    async def restore_backup(
        self,
        backup_key: str,
        verify_checksum: bool = True,
    ) -> dict[str, Any]:
        """Restore database from backup.

        Args:
            backup_key: Storage key of backup to restore
            verify_checksum: Whether to verify backup integrity

        Returns:
            Restore metadata

        Raises:
            StorageError: If restore fails
            ValidationError: If backup is corrupted
        """
        self.logger.info(f"Restoring backup: {backup_key}")

        try:
            # Retrieve backup
            backup_bytes = await self.storage_provider.retrieve(backup_key)
            backup_json = backup_bytes.decode("utf-8")
            backup_data = json.loads(backup_json)

            # Verify checksum if requested
            if verify_checksum:
                stored_checksum = backup_data["metadata"].get("checksum")
                if stored_checksum:
                    # Recalculate checksum without the checksum field
                    backup_data_copy = backup_data.copy()
                    backup_data_copy["metadata"] = backup_data["metadata"].copy()
                    del backup_data_copy["metadata"]["checksum"]
                    if "size_bytes" in backup_data_copy["metadata"]:
                        del backup_data_copy["metadata"]["size_bytes"]

                    recalc_json = json.dumps(backup_data_copy, default=str)
                    recalc_checksum = self._calculate_checksum(recalc_json.encode())

                    if recalc_checksum != stored_checksum:
                        raise ValidationError(
                            "Backup checksum mismatch - backup may be corrupted"
                        )

            # Restore each table
            tables = backup_data["metadata"]["tables"]
            restored_counts = {}

            for table_name in tables:
                self.logger.info(f"Restoring table: {table_name}")

                # Clear existing data
                await self.session.execute(text(f"TRUNCATE TABLE {table_name} CASCADE"))

                # Import data
                table_data = backup_data["data"].get(table_name, [])
                await self._import_table_data(table_name, table_data)
                restored_counts[table_name] = len(table_data)

                self.logger.info(f"Restored {len(table_data)} rows to {table_name}")

            await self.session.commit()

            self.logger.info(f"Successfully restored backup: {backup_key}")

            return {
                "backup_key": backup_key,
                "restored_at": datetime.now(UTC).isoformat(),
                "tables": restored_counts,
                "backup_created_at": backup_data["metadata"]["created_at"],
            }

        except Exception as e:
            await self.session.rollback()
            self.logger.error(f"Failed to restore backup: {e}")
            raise StorageError(f"Failed to restore backup: {e}") from e

    async def list_backups(self) -> list[dict[str, Any]]:
        """List all available backups.

        Returns:
            List of backup metadata
        """
        try:
            backup_keys = await self.storage_provider.list(self.backup_prefix)

            backups = []
            for key in backup_keys:
                # Extract metadata from key
                filename = Path(key).name
                parts = filename.replace(".json", "").split("_")

                if len(parts) >= 3:
                    backup_type = parts[0]
                    timestamp_str = "_".join(parts[1:3])

                    try:
                        created_at = datetime.strptime(
                            timestamp_str,
                            "%Y%m%d_%H%M%S",
                        )
                        backups.append(
                            {
                                "backup_key": key,
                                "backup_type": backup_type,
                                "created_at": created_at.isoformat(),
                            }
                        )
                    except ValueError:
                        self.logger.warning(f"Could not parse backup key: {key}")

            # Sort by created_at descending
            backups.sort(key=lambda x: x["created_at"], reverse=True)

            return backups

        except Exception as e:
            self.logger.error(f"Failed to list backups: {e}")
            raise StorageError(f"Failed to list backups: {e}") from e

    async def cleanup_old_backups(self) -> int:
        """Clean up backups older than retention period.

        Returns:
            Number of backups deleted
        """
        self.logger.info(f"Cleaning up backups older than {self.retention_days} days")

        try:
            backups = await self.list_backups()
            cutoff_date = datetime.now(UTC) - timedelta(days=self.retention_days)

            deleted_count = 0
            for backup in backups:
                created_at = datetime.fromisoformat(backup["created_at"])
                if created_at < cutoff_date:
                    self.logger.info(f"Deleting old backup: {backup['backup_key']}")
                    await self.storage_provider.delete(backup["backup_key"])
                    deleted_count += 1

            self.logger.info(f"Deleted {deleted_count} old backups")
            return deleted_count

        except Exception as e:
            self.logger.error(f"Failed to cleanup old backups: {e}")
            raise StorageError(f"Failed to cleanup old backups: {e}") from e

    async def verify_backup_integrity(self, backup_key: str) -> bool:
        """Verify backup integrity without restoring.

        Args:
            backup_key: Storage key of backup to verify

        Returns:
            True if backup is valid
        """
        try:
            backup_bytes = await self.storage_provider.retrieve(backup_key)
            backup_json = backup_bytes.decode("utf-8")
            backup_data = json.loads(backup_json)

            # Check required fields
            if "metadata" not in backup_data or "data" not in backup_data:
                return False

            # Verify checksum if present
            stored_checksum = backup_data["metadata"].get("checksum")
            if stored_checksum:
                backup_data_copy = backup_data.copy()
                backup_data_copy["metadata"] = backup_data["metadata"].copy()
                del backup_data_copy["metadata"]["checksum"]
                if "size_bytes" in backup_data_copy["metadata"]:
                    del backup_data_copy["metadata"]["size_bytes"]

                recalc_json = json.dumps(backup_data_copy, default=str)
                recalc_checksum = self._calculate_checksum(recalc_json.encode())

                if recalc_checksum != stored_checksum:
                    return False

            return True

        except Exception as e:
            self.logger.error(f"Failed to verify backup integrity: {e}")
            return False

    async def create_emergency_backup(self) -> dict[str, Any]:
        """Create an emergency backup before critical operations.

        Returns:
            Backup metadata
        """
        self.logger.warning("Creating emergency backup")
        return await self.create_backup(backup_type="emergency")
