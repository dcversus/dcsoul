"""Enhanced migration service with advanced features.

This service provides enhanced migration capabilities including:
- Migration chain validation
- Dependency analysis
- Rollback verification
- Performance monitoring
- Detailed diagnostics"""

import logging
import os
import time
from datetime import datetime, timezone
from subprocess import run
from typing import Optional, Union

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncEngine

from src.core.services.migration_validator import MigrationValidator

logger = logging.getLogger(__name__)


class EnhancedMigrationService:
    """Enhanced migration service with advanced capabilities."""

    def __init__(
        self, engine: AsyncEngine, alembic_config_path: str = "alembic/alembic.ini"
    ) -> None:
        self.engine = engine
        self.alembic_cfg = Config(alembic_config_path)
        self.script_dir = ScriptDirectory.from_config(self.alembic_cfg)
        self.validator = MigrationValidator(engine, alembic_config_path)
        self._migration_cache = {}

    async def comprehensive_migration_check(self) -> dict:
        """Perform comprehensive migration check with validation."""
        start_time = time.time()

        try:
            # First, validate the migration system
            validation_results = await self.validator.validate_migration_system()

            # Then check migration status
            migration_status = await self._check_migration_status()

            # Combine results
            results = {
                "validation": validation_results,
                "migration_status": migration_status,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "execution_time": time.time() - start_time,
            }

            # Provide recommendations
            results["recommendations"] = self._generate_recommendations(results)

            # Determine if migrations should proceed
            results["can_proceed"] = self._can_proceed_with_migrations(results)

            return results

        except Exception as e:
            return {
                "validation": {"status": "ERROR", "error": str(e)},
                "migration_status": None,
                "recommendations": [f"Critical error: {e!s}"],
                "can_proceed": False,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "execution_time": time.time() - start_time,
            }

    async def _check_migration_status(self) -> dict:
        """Check current migration status."""
        try:
            # Get current database revision
            async with self.engine.connect() as conn:
                current_rev = await conn.run_sync(
                    lambda sync_conn: MigrationContext.configure(
                        sync_conn
                    ).get_current_revision()
                )

            # Get head revision from scripts
            head_rev = self.script_dir.get_current_head()

            # Get migration history
            migrations = list(self.script_dir.walk_revisions("head", "base"))
            migration_history = [
                {
                    "revision": m.revision,
                    "down_revision": m.down_revision,
                    "doc": m.doc[:100] if m.doc else None,
                }
                for m in migrations
            ]

            return {
                "status": "PASS",
                "current_revision": current_rev,
                "head_revision": head_rev,
                "needs_migration": current_rev != head_rev,
                "migration_count": len(migrations),
                "migration_history": migration_history,
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
                "current_revision": None,
                "head_revision": None,
                "needs_migration": None,
            }

    def _generate_recommendations(self, results: dict) -> list[str]:
        """Generate recommendations based on migration status."""
        recommendations = []

        validation = results.get("validation", {})
        migration_status = results.get("migration_status")

        # Validation-based recommendations
        if validation.get("health_score", 0) < 75:
            recommendations.append("⚠️ Migration system health is below optimal level")

        if validation.get("migration_chain", {}).get("branches_detected"):
            recommendations.append(
                "🔧 Fix migration chain branching issues before proceeding"
            )

        missing_tables = validation.get("database_tables", {}).get("missing_tables", [])
        if missing_tables:
            recommendations.append(
                f"📋 Create migrations for missing tables: {', '.join(missing_tables)}"
            )

        # Migration status recommendations
        if migration_status and migration_status.get("needs_migration"):
            if self._should_auto_migrate():
                recommendations.append(
                    "🔄 Auto-migration is enabled and will be performed"
                )
            else:
                recommendations.append(
                    "🔧 Manual migration required: alembic upgrade head"
                )

        # Performance recommendations
        if results.get("execution_time", 0) > 5.0:
            recommendations.append("⏱️ Migration check is taking longer than expected")

        if not recommendations:
            recommendations.append("✅ Migration system is healthy")

        return recommendations

    def _can_proceed_with_migrations(self, results: dict) -> Union[str, list, bool]:
        """Determine if migrations can safely proceed."""
        validation = results.get("validation", {})

        # Critical issues that block migrations
        critical_blockers = [
            validation.get("health_score", 0) < 50,
            validation.get("migration_chain", {}).get("status") == "ERROR",
            validation.get("database_tables", {}).get("status") == "ERROR",
        ]

        return not any(critical_blockers)

    def _should_auto_migrate(self) -> Union[str, list, bool]:
        """Determine if auto-migration should be performed."""
        database_url = os.getenv("DATABASE_URL", "")

        # Don't auto-migrate SQLite
        if "sqlite" in database_url.lower():
            return False

        # Don't auto-migrate in production
        base_url = os.getenv("BASE_URL", "")
        env = os.getenv("ENV", "").lower()

        if (
            base_url
            and "example.com" not in base_url
            and "localhost" not in base_url
            and "127.0.0.1" not in base_url
        ) or env in ("prod", "production"):
            return False

        # Auto-migrate for PostgreSQL in development/staging
        return bool(
            "postgresql" in database_url.lower() or "postgres" in database_url.lower()
        )

    async def safe_migrate(self, dry_run: Union[str, list, bool] = True) -> dict:
        """Perform safe migration with comprehensive checks."""
        start_time = time.time()

        try:
            # First, comprehensive check
            check_results = await self.comprehensive_migration_check()

            if not check_results["can_proceed"]:
                return {
                    "status": "ABORTED",
                    "reason": "Migration system issues detected",
                    "check_results": check_results,
                    "execution_time": time.time() - start_time,
                }

            if not check_results["migration_status"]["needs_migration"]:
                return {
                    "status": "UP_TO_DATE",
                    "reason": "Database is already up to date",
                    "check_results": check_results,
                    "execution_time": time.time() - start_time,
                }

            if dry_run:
                return {
                    "status": "DRY_RUN_SUCCESS",
                    "reason": "Migration would proceed safely",
                    "check_results": check_results,
                    "execution_time": time.time() - start_time,
                }

            # Perform actual migration
            migration_result = await self._perform_migration()

            return {
                "status": "SUCCESS",
                "reason": "Migration completed successfully",
                "migration_result": migration_result,
                "check_results": check_results,
                "execution_time": time.time() - start_time,
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "reason": f"Migration failed: {e!s}",
                "error": str(e),
                "execution_time": time.time() - start_time,
            }

    async def _perform_migration(self) -> dict:
        """Perform the actual database migration."""
        logger.info("🔄 Performing database migration...")

        try:
            # Run alembic upgrade
            result = run(
                ["alembic", "upgrade", "head"],
                capture_output=True,
                text=True,
                timeout=300,  # 5 minute timeout
            )

            if result.returncode == 0:
                logger.info("✅ Migration completed successfully")
                return {
                    "returncode": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                }
            else:
                logger.error(f"❌ Migration failed: {result.stderr}")
                raise Exception(
                    f"Migration failed with code {result.returncode}: {result.stderr}"
                )

        except Exception as e:
            logger.error(f"❌ Migration error: {e}")
            raise

    async def rollback_migration(self, target_revision: Optional[str] = None) -> dict:
        """Rollback migration to target revision."""
        try:
            if target_revision:
                revision_arg = target_revision
            else:
                # Rollback one revision back
                current_rev = await self._get_current_revision()
                if not current_rev:
                    raise Exception("Cannot determine current revision")
                revision_arg = f"{current_rev}:-1"

            logger.info(f"🔄 Rolling back migration to {revision_arg}...")

            result = run(
                ["alembic", "downgrade", revision_arg],
                capture_output=True,
                text=True,
                timeout=300,
            )

            if result.returncode == 0:
                logger.info("✅ Rollback completed successfully")
                return {
                    "status": "SUCCESS",
                    "target_revision": revision_arg,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                }
            else:
                logger.error(f"❌ Rollback failed: {result.stderr}")
                raise Exception(
                    f"Rollback failed with code {result.returncode}: {result.stderr}"
                )

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
                "target_revision": revision_arg if "revision_arg" in locals() else None,
            }

    async def _get_current_revision(self) -> Optional[str]:
        """Get current database revision."""
        try:
            async with self.engine.connect() as conn:
                return await conn.run_sync(
                    lambda sync_conn: MigrationContext.configure(
                        sync_conn
                    ).get_current_revision()
                )
        except Exception:
            return None

    async def generate_migration_diagnostics(self) -> str:
        """Generate comprehensive migration diagnostics report."""
        await self.validator.validate_migration_system()
        migration_report = await self.validator.generate_migration_report()

        # Add enhanced diagnostics
        diagnostics = [
            "ENHANCED MIGRATION DIAGNOSTICS",
            "=" * 50,
            f"Generated at: {datetime.now(timezone.utc).isoformat()}",
            "",
            "VALIDATION REPORT:",
            "-" * 20,
            migration_report,
            "",
            "SYSTEM CONFIGURATION:",
            "-" * 20,
        ]

        # Add system configuration info
        try:
            db_url = (
                os.getenv("DATABASE_URL", "").split("@")[-1]
                if "@" in os.getenv("DATABASE_URL", "")
                else "N/A"
            )
            diagnostics.extend(
                [
                    f"Database Type: {self._get_database_type()}",
                    f"Database Host: {db_url}",
                    f"Environment: {os.getenv('ENV', 'development')}",
                    f"Auto-migrate: {self._should_auto_migrate()}",
                ]
            )
        except Exception as e:
            diagnostics.append(f"Configuration Error: {e}")

        diagnostics.extend(
            [
                "",
                "RECOMMENDATIONS:",
                "-" * 15,
            ]
        )

        check_results = await self.comprehensive_migration_check()
        diagnostics.extend(
            f"  {recommendation}"
            for recommendation in check_results.get("recommendations", [])
        )

        diagnostics.extend(
            [
                "",
                "NEXT STEPS:",
                "-" * 10,
            ]
        )

        if check_results.get("can_proceed"):
            if check_results.get("migration_status", {}).get("needs_migration"):
                if self._should_auto_migrate():
                    diagnostics.append(
                        "  → Auto-migration will be performed on startup"
                    )
                else:
                    diagnostics.append("  → Run manual migration: alembic upgrade head")
            else:
                diagnostics.append("  → Database is up to date, no action needed")
        else:
            diagnostics.append(
                "  → Fix critical issues before proceeding with migrations"
            )

        return "\n".join(diagnostics)

    def _get_database_type(self) -> str:
        """Determine database type from DATABASE_URL."""
        database_url = os.getenv("DATABASE_URL", "").lower()
        if "postgresql" in database_url or "postgres" in database_url:
            return "PostgreSQL"
        elif "sqlite" in database_url:
            return "SQLite"
        else:
            return "Unknown"

    async def cleanup_migration_cache(self):
        """Clean up migration cache to free memory."""
        self._migration_cache.clear()
        logger.info("Migration cache cleared")

    def get_migration_statistics(self) -> dict:
        """Get migration system statistics."""
        try:
            migrations = list(self.script_dir.walk_revisions("head", "base"))

            return {
                "total_migrations": len(migrations),
                "current_head": self.script_dir.get_current_head(),
                "heads": self.script_dir.get_heads(),
                "migration_count": len(migrations),
                "cache_size": len(self._migration_cache),
            }
        except Exception as e:
            return {
                "error": str(e),
                "total_migrations": 0,
                "current_head": None,
                "heads": [],
                "migration_count": 0,
                "cache_size": 0,
            }


# Convenience functions for backward compatibility
async def enhanced_check_migrations(
    engine: AsyncEngine,
) -> Union[str, list, bool]:
    """Enhanced migration check with comprehensive validation."""
    service = EnhancedMigrationService(engine)
    results = await service.comprehensive_migration_check()

    if not results["can_proceed"]:
        logger.error("❌ Migration system issues detected - cannot proceed")
        for recommendation in results.get("recommendations", []):
            logger.error(f"  {recommendation}")
        return False

    migration_status = results.get("migration_status")
    if migration_status and migration_status.get("needs_migration"):
        if service._should_auto_migrate():
            logger.info("🔄 Auto-migration enabled - will migrate automatically")
            return True
        else:
            logger.error("❌ Manual migration required")
            return False

    logger.info("✅ Database migrations up to date")
    return True


async def safe_perform_migration(
    engine: AsyncEngine, dry_run: Union[str, list, bool] = True
) -> dict:
    """Safely perform migration with comprehensive checks."""
    service = EnhancedMigrationService(engine)
    return await service.safe_migrate(dry_run=dry_run)


# Export functions and classes
__all__ = [
    "EnhancedMigrationService",
    "enhanced_check_migrations",
    "safe_perform_migration",
]
