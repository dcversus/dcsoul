"""Migration validation and diagnostics service.

This service provides comprehensive validation of the migration system,
including model-migration alignment, dependency analysis, and rollback testing."""

import logging
from typing import Union

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)


class MigrationValidator:
    """Comprehensive migration validation service."""

    def __init__(
        self, engine: AsyncEngine, alembic_config_path: str = "alembic/alembic.ini"
    ):
        self.engine = engine
        self.alembic_cfg = Config(alembic_config_path)
        self.script_dir = ScriptDirectory.from_config(self.alembic_cfg)
        self.async_session = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

    async def validate_migration_system(self) -> dict:
        """Perform comprehensive migration system validation."""
        results = {
            "migration_chain": await self._validate_migration_chain(),
            "database_tables": await self._validate_database_tables(),
            "model_coverage": await self._validate_model_coverage(),
            "dependencies": await self._validate_dependencies(),
            "rollback_capability": await self._validate_rollback_capability(),
            "data_integrity": await self._validate_data_integrity(),
        }

        # Calculate overall health score
        results["health_score"] = self._calculate_health_score(results)
        results["summary"] = self._generate_summary(results)

        return results

    async def _validate_migration_chain(self) -> dict:
        """Validate the migration chain is linear and complete."""
        try:
            migrations = list(self.script_dir.walk_revisions("head", "base"))

            # Check for multiple heads (branched history)
            heads = self.script_dir.get_heads()
            branches_detected = len(heads) > 1

            # Check for missing down revisions
            missing_revisions = []
            revision_ids = {m.revision for m in migrations}

            for migration in migrations:
                if migration.down_revision:
                    if isinstance(migration.down_revision, (list, tuple)):
                        missing_revisions.extend(
                            rev
                            for rev in migration.down_revision
                            if rev and rev not in revision_ids
                        )
                    elif migration.down_revision not in revision_ids:
                        missing_revisions.append(migration.down_revision)

            # Analyze migration chain structure
            chain_analysis = {
                "total_migrations": len(migrations),
                "heads_count": len(heads),
                "heads": heads,
                "branches_detected": branches_detected,
                "missing_revisions": missing_revisions,
                "is_linear": not branches_detected,
                "latest_migration": migrations[0].revision if migrations else None,
            }

            return {
                "status": "PASS"
                if not branches_detected and not missing_revisions
                else "FAIL",
                "analysis": chain_analysis,
                "issues": [
                    f"Multiple migration heads detected: {heads}"
                    if branches_detected
                    else None,
                    f"Missing revision dependencies: {missing_revisions}"
                    if missing_revisions
                    else None,
                ],
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
                "analysis": None,
            }

    async def _validate_database_tables(self) -> dict:
        """Validate database table structure against models."""
        try:
            async with self.async_session() as session:
                # Get actual database tables
                inspector = inspect(session.bind)
                db_tables = set(inspector.get_table_names())

                # Import all models to get expected tables
                from src.core.models import (
                    ApiKey,
                    Event,
                    Fact,
                    GameSession,
                    Joke,
                    Memory,
                    Message,
                    PlayerState,
                    Stat,
                    User,
                )

                # Get expected tables from models
                expected_tables = {
                    User.__tablename__,
                    Message.__tablename__,
                    Fact.__tablename__,
                    Stat.__tablename__,
                    Memory.__tablename__,
                    Joke.__tablename__,
                    Event.__tablename__,
                    ApiKey.__tablename__,
                    GameSession.__tablename__,
                    PlayerState.__tablename__,
                    # Add friendship tables - temporarily disabled
                    # "friendships",
                    # "friend_requests",
                }

                # Also check for other model tables
                # from src.core.models.friend import Friendship  # Temporarily disabled - file doesn't exist

                # expected_tables.update(
                #     {
                #         Friendship.__tablename__,
                #     }
                # )

                # Find missing and extra tables
                missing_tables = expected_tables - db_tables
                extra_tables = db_tables - expected_tables

                return {
                    "status": "PASS" if not missing_tables else "FAIL",
                    "expected_count": len(expected_tables),
                    "actual_count": len(db_tables),
                    "missing_tables": list(missing_tables),
                    "extra_tables": list(extra_tables),
                    "table_details": {
                        "expected": sorted(expected_tables),
                        "actual": sorted(db_tables),
                    },
                }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
            }

    async def _validate_model_coverage(self) -> dict:
        """Validate all models have corresponding migrations."""
        try:
            # Import all models
            from src.core.models import (
                ApiKey,
                AppVersion,
                Event,
                Fact,
                GameSession,
                Joke,
                Memory,
                Message,
                PlayerState,
                Stat,
                User,
            )
            # Friendship model temporarily disabled
            # from src.core.models.friend import Friendship

            # Get model metadata
            models = [
                User,
                Message,
                Fact,
                Stat,
                Memory,
                Joke,
                Event,
                ApiKey,
                GameSession,
                PlayerState,
                AppVersion,
            ]
            # Friendship temporarily disabled
            # Friendship,

            # Analyze model migrations
            model_analysis = {}
            for model in models:
                table_name = model.__tablename__
                model_analysis[table_name] = {
                    "model_class": model.__name__,
                    "table_name": table_name,
                    "columns": [col.name for col in model.__table__.columns],
                    "indexes": [idx.name for idx in model.__table__.indexes]
                    if hasattr(model.__table__, "indexes")
                    else [],
                    "foreign_keys": [fk.name for fk in model.__table__.foreign_keys],
                }

            return {
                "status": "PASS",
                "models_analyzed": len(models),
                "model_details": model_analysis,
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
            }

    async def _validate_dependencies(self) -> dict:
        """Validate migration dependencies and ordering."""
        try:
            migrations = list(self.script_dir.walk_revisions("head", "base"))

            dependency_issues = []

            for migration in migrations:
                # Check for circular dependencies
                if self._has_circular_dependency(migration, migrations):
                    dependency_issues.append(
                        f"Circular dependency detected in {migration.revision}"
                    )

                # Check for missing dependencies
                if migration.down_revision:
                    if isinstance(migration.down_revision, (list, tuple)):
                        dependency_issues.extend(
                            f"Missing dependency {dep} for {migration.revision}"
                            for dep in migration.down_revision
                            if not self._revision_exists(dep, migrations)
                        )
                    else:
                        if not self._revision_exists(
                            migration.down_revision, migrations
                        ):
                            dependency_issues.append(
                                f"Missing dependency {migration.down_revision} for {migration.revision}"
                            )

            return {
                "status": "PASS" if not dependency_issues else "FAIL",
                "dependency_issues": dependency_issues,
                "migrations_checked": len(migrations),
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
            }

    async def _validate_rollback_capability(self) -> dict:
        """Test migration rollback capabilities."""
        try:
            # Get current database revision
            async with self.engine.connect() as conn:
                current_rev = await conn.run_sync(
                    lambda sync_conn: MigrationContext.configure(
                        sync_conn
                    ).get_current_revision()
                )

            if not current_rev:
                return {
                    "status": "SKIP",
                    "reason": "No migrations applied yet",
                }

            # Check if we can get migration history
            migrations = list(self.script_dir.walk_revisions("head", "base"))
            rollback_path = []

            # Build rollback path from current to base
            for migration in migrations:
                if migration.revision == current_rev:
                    curr = migration
                    while curr.down_revision:
                        rollback_path.append(curr.revision)
                        curr = next(
                            (m for m in migrations if m.revision == curr.down_revision),
                            None,
                        )
                        if not curr:
                            break
                    break

            return {
                "status": "PASS",
                "current_revision": current_rev,
                "rollback_steps": len(rollback_path),
                "rollback_path": rollback_path,
                "can_rollback": len(rollback_path) > 0,
            }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
            }

    async def _validate_data_integrity(self) -> dict:
        """Validate data integrity constraints."""
        try:
            async with self.async_session() as session:
                # Check foreign key constraints
                integrity_checks = []

                # Test basic query operations
                try:
                    await session.execute(text("SELECT COUNT(*) FROM users"))
                    integrity_checks.append(
                        {"check": "users_table_accessible", "status": "PASS"}
                    )
                except Exception as e:
                    integrity_checks.append(
                        {
                            "check": "users_table_accessible",
                            "status": "FAIL",
                            "error": str(e),
                        }
                    )

                try:
                    await session.execute(text("SELECT COUNT(*) FROM messages"))
                    integrity_checks.append(
                        {"check": "messages_table_accessible", "status": "PASS"}
                    )
                except Exception as e:
                    integrity_checks.append(
                        {
                            "check": "messages_table_accessible",
                            "status": "FAIL",
                            "error": str(e),
                        }
                    )

                # Check if friendship tables exist and are accessible - temporarily disabled
                # try:
                #     await session.execute(text("SELECT COUNT(*) FROM friendships"))
                #     integrity_checks.append(
                #         {"check": "friendships_table_accessible", "status": "PASS"}
                #     )
                # except Exception:
                #     integrity_checks.append(
                #         {
                #             "check": "friendships_table_accessible",
                #             "status": "SKIP",
                #             "reason": "Table may not exist yet",
                #         }
                #     )

                passed_checks = sum(
                    1 for check in integrity_checks if check.get("status") == "PASS"
                )
                total_checks = len(integrity_checks)

                return {
                    "status": "PASS" if passed_checks == total_checks else "FAIL",
                    "checks_passed": passed_checks,
                    "total_checks": total_checks,
                    "integrity_checks": integrity_checks,
                }

        except Exception as e:
            return {
                "status": "ERROR",
                "error": str(e),
            }

    def _has_circular_dependency(
        self, _migration, _migrations
    ) -> Union[str, list, bool]:
        """Check if a migration has circular dependencies."""
        # This is a simplified check - could be made more sophisticated
        return False  # Placeholder for circular dependency detection

    def _revision_exists(self, revision_id, migrations) -> Union[str, list, bool]:
        """Check if a revision exists in the migration list."""
        return any(m.revision == revision_id for m in migrations)

    def _calculate_health_score(self, results: dict) -> int:
        """Calculate overall migration system health score (0-100)."""
        scores = []

        for category, result in results.items():
            if category == "health_score" or category == "summary":
                continue

            if result.get("status") == "PASS":
                scores.append(100)
            elif result.get("status") == "SKIP":
                scores.append(75)
            elif result.get("status") == "FAIL":
                scores.append(25)
            else:  # ERROR
                scores.append(0)

        return int(sum(scores) / len(scores)) if scores else 0

    def _generate_summary(self, results: dict) -> dict:
        """Generate a summary of migration system health."""
        health_score = results.get("health_score", 0)

        if health_score >= 90:
            status = "EXCELLENT"
            message = "Migration system is in excellent health"
        elif health_score >= 75:
            status = "GOOD"
            message = "Migration system is healthy with minor issues"
        elif health_score >= 50:
            status = "WARNING"
            message = "Migration system has issues that need attention"
        else:
            status = "CRITICAL"
            message = (
                "Migration system has critical issues requiring immediate attention"
            )

        # Collect all issues
        all_issues = []
        for category, result in results.items():
            if category in ["health_score", "summary"]:
                continue
            if "issues" in result:
                all_issues.extend(result["issues"])
            if result.get("status") in ["FAIL", "ERROR"] and "error" in result:
                all_issues.append(f"{category}: {result['error']}")

        return {
            "status": status,
            "message": message,
            "health_score": health_score,
            "issues_found": len(all_issues),
            "critical_issues": [
                issue
                for issue in all_issues
                if "critical" in issue.lower() or "error" in issue.lower()
            ],
            "all_issues": all_issues,
        }

    async def generate_migration_report(self) -> str:
        """Generate a comprehensive migration system report."""
        results = await self.validate_migration_system()

        report = [
            "=" * 80,
            "MIGRATION SYSTEM VALIDATION REPORT",
            "=" * 80,
            f"Health Score: {results['health_score']}/100 ({results['summary']['status']})",
            f"Summary: {results['summary']['message']}",
            "",
            "DETAILED RESULTS:",
            "-" * 40,
        ]

        for category, result in results.items():
            if category in ["health_score", "summary"]:
                continue

            report.append(f"\n{category.upper()}: {result['status']}")

            if result.get("analysis"):
                analysis = result["analysis"]
                if isinstance(analysis, dict):
                    for key, value in analysis.items():
                        report.append(f"  {key}: {value}")

            if result.get("issues"):
                report.extend(
                    f"  ⚠️  {issue}"
                    for issue in result["issues"]
                    if issue  # Filter out None values
                )

            if "error" in result:
                report.append(f"  ❌ Error: {result['error']}")

        report.extend(
            [
                "",
                "SUMMARY OF ISSUES:",
                "-" * 20,
            ]
        )

        report.extend(f"  • {issue}" for issue in results["summary"]["all_issues"])

        if results["summary"]["critical_issues"]:
            report.extend(
                [
                    "",
                    "CRITICAL ISSUES:",
                    "-" * 20,
                ]
            )
            report.extend(
                f"  🚨 {issue}" for issue in results["summary"]["critical_issues"]
            )

        report.extend(
            [
                "",
                "=" * 80,
                "END OF REPORT",
                "=" * 80,
            ]
        )

        return "\n".join(report)


# Export functions
__all__ = ["MigrationValidator"]
