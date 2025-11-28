"""Enhanced Status Service for comprehensive system monitoring.

This service provides detailed system status information including:
- Database connectivity and performance
- Service health checks
- Background task status
- System resource usage
- Error tracking and alerts
"""

import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from .service import (
    calculate_uptime,
    extract_version_from_pyproject,
    get_system_metrics,
)

try:
    from src.infrastructure.cache.redis_service import redis_service
except ImportError:
    redis_service = None

try:
    from src.core.services.llm_service import LLMService
except ImportError:
    LLMService = None

logger = logging.getLogger(__name__)


@dataclass
class Thought:
    """Thought data structure for LLM-generated insights."""

    content: str
    category: str
    impact: str
    confidence: float
    timestamp: str


class EnhancedStatusService:
    """Enhanced status service for comprehensive system monitoring.

    Provides detailed system status information including database health,
    background tasks, service availability, and system metrics.
    """

    def __init__(self, db_engine: Optional[AsyncEngine] = None):
        """Initialize the enhanced status service.

        Args:
            db_engine: SQLAlchemy async engine for database connectivity
        """
        self.db_engine = db_engine
        self.start_time = time.time()
        self.version = extract_version_from_pyproject()
        self._last_health_check: Optional[dict[str, Any]] = None
        self._last_health_check_time: Optional[float] = None

    async def get_full_status(self) -> dict[str, Any]:
        """Get comprehensive system status.

        Returns:
            Dictionary containing complete system status information.
        """
        status = {
            "version": self.version,
            "uptime": calculate_uptime(self.start_time),
            "start_time": datetime.fromtimestamp(self.start_time).isoformat(),
            "timestamp": datetime.now().isoformat(),
            "system": get_system_metrics(),
        }

        # Add database status if available
        if self.db_engine:
            status["database"] = await self._get_database_status()

        # Add background task status
        status["background_tasks"] = await self._get_background_task_status()

        # Add external service status
        status["services"] = await self._get_service_status()

        return status

    async def get_health_status(self) -> tuple[bool, dict[str, Any]]:
        """Get health check status.

        Returns:
            Tuple of (is_healthy, health_details)
        """
        health_details: dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "checks": {},
            "overall_status": "unknown",
        }

        # Track overall health
        all_healthy = True

        # Database health check
        if self.db_engine:
            db_healthy, db_info = await self._check_database_health()
            health_details["checks"]["database"] = {
                "status": "healthy" if db_healthy else "unhealthy",
                "details": db_info,
            }
            all_healthy = all_healthy and db_healthy
        else:
            health_details["checks"]["database"] = {
                "status": "disabled",
                "details": "Database engine not configured",
            }

        # Service health checks
        services_health = await self._check_services_health()
        health_details["checks"]["services"] = services_health
        service_healthy = all(
            check.get("status") == "healthy" for check in services_health.values()
        )
        all_healthy = all_healthy and service_healthy

        # Background task health
        bg_tasks_healthy, bg_info = await self._check_background_tasks_health()
        health_details["checks"]["background_tasks"] = {
            "status": "healthy" if bg_tasks_healthy else "warning",
            "details": bg_info,
        }

        # Set overall status
        health_details["overall_status"] = "healthy" if all_healthy else "unhealthy"

        # Cache the health check
        self._last_health_check = health_details
        self._last_health_check_time = time.time()

        return all_healthy, health_details

    async def _get_database_status(self) -> dict[str, Any]:
        """Get detailed database status information.

        Returns:
            Dictionary with database status details.
        """
        if not self.db_engine:
            return {"status": "disabled", "message": "Database not configured"}

        try:
            async with self.db_engine.begin() as conn:
                # Get connection info
                result = await conn.execute(text("SELECT 1"))
                result.fetchone()

                # Get table counts (basic)
                tables = {}

                # Execute all queries with individual error handling
                try:
                    # Try users table
                    query = text("SELECT COUNT(*) FROM users")
                    users_result = await conn.execute(query)
                    tables["users"] = users_result.scalar()
                except Exception:
                    tables["users"] = "error"

                try:
                    # Try messages table
                    query = text("SELECT COUNT(*) FROM messages")
                    messages_result = await conn.execute(query)
                    tables["messages"] = messages_result.scalar()
                except Exception:
                    tables["messages"] = "error"

                try:
                    # Try memories table
                    query = text("SELECT COUNT(*) FROM memories")
                    memories_result = await conn.execute(query)
                    tables["memories"] = memories_result.scalar()
                except Exception:
                    tables["memories"] = "error"

                try:
                    # Try api_keys table
                    query = text("SELECT COUNT(*) FROM api_keys")
                    api_keys_result = await conn.execute(query)
                    tables["api_keys"] = api_keys_result.scalar()
                except Exception:
                    tables["api_keys"] = "error"

                return {
                    "status": "connected",
                    "message": "Database connection successful",
                    "tables": tables,
                }

        except Exception as e:
            logger.error(f"Database status check failed: {e}")
            return {
                "status": "error",
                "message": str(e),
            }

    async def _check_database_health(self) -> tuple[bool, dict[str, Any]]:
        """Check database health with simple query.

        Returns:
            Tuple of (is_healthy, details)
        """
        if not self.db_engine:
            return False, {"message": "Database not configured"}

        try:
            async with self.db_engine.begin() as conn:
                result = await conn.execute(text("SELECT 1"))
                result.fetchone()
                return True, {"message": "Database responsive"}

        except Exception as e:
            return False, {"message": f"Database error: {e!s}"}

    async def _get_background_task_status(self) -> dict[str, Any]:
        """Get status of background tasks.

        Returns:
            Dictionary with background task status.
        """
        # This would be integrated with actual background task services
        # For now, return a basic status
        return {
            "thoughts_generation": {
                "status": "running",
                "last_run": datetime.now().isoformat(),
            },
            "crypto_analysis": {
                "status": "scheduled",
                "next_run": "unknown",
            },
            "memory_processing": {
                "status": "idle",
                "processed_count": 0,
            },
        }

    async def _check_background_tasks_health(self) -> tuple[bool, dict[str, Any]]:
        """Check health of background task systems.

        Returns:
            Tuple of (is_healthy, details)
        """
        # Basic health check - would integrate with actual background services
        return True, {"message": "Background tasks system operational"}

    async def _get_service_status(self) -> dict[str, Any]:
        """Get status of external services.

        Returns:
            Dictionary with external service status.
        """
        services = {
            "openai_api": {
                "status": "unknown",
                "message": "API key not configured",
            },
            "redis": {
                "status": "unknown",
                "message": "Redis not configured",
            },
        }

        # Check OpenAI API key

        if os.getenv("OPENAI_API_KEY"):
            services["openai_api"] = {
                "status": "configured",
                "message": "API key present",
            }

        # Check Redis (if available)
        try:
            if redis_service:
                # Test Redis connection
                await redis_service.ping()
                services["redis"] = {
                    "status": "connected",
                    "message": "Redis connection successful",
                }
        except Exception:
            pass  # Redis not available or not connected

        return services

    async def _check_services_health(self) -> dict[str, Any]:
        """Check health of external services.

        Returns:
            Dictionary with service health information.
        """
        services = {}

        # OpenAI service

        if os.getenv("OPENAI_API_KEY"):
            services["openai"] = {
                "status": "configured",
                "details": "API key present",
            }
        else:
            services["openai"] = {
                "status": "missing",
                "details": "OpenAI API key not configured",
            }

        # Redis service
        try:
            if redis_service:
                await redis_service.ping()
                services["redis"] = {
                    "status": "connected",
                    "details": "Redis connection successful",
                }
            else:
                services["redis"] = {
                    "status": "disabled",
                    "details": "Redis service not initialized",
                }
        except Exception as e:
            services["redis"] = {
                "status": "error",
                "details": f"Redis connection failed: {e!s}",
            }

        # Bot tokens
        bot_tokens = {
            "telegram": bool(os.getenv("BOT_TOKEN")),
            "discord": bool(os.getenv("DISCORD_BOT_TOKEN")),
        }

        for platform, has_token in bot_tokens.items():
            token_status = "present" if has_token else "missing"
            services[f"{platform}_bot"] = {
                "status": "configured" if has_token else "missing",
                "details": f"{platform.title()} bot token {token_status}",
            }

        return services

    def get_cached_health(self, max_age_seconds: int = 30) -> Optional[dict[str, Any]]:
        """Get cached health check results if available and fresh.

        Args:
            max_age_seconds: Maximum age of cached results in seconds

        Returns:
            Cached health details or None if not available or too old.
        """
        if (
            not self._last_health_check
            or not self._last_health_check_time
            or (time.time() - self._last_health_check_time) > max_age_seconds
        ):
            return None

        return self._last_health_check

    async def generate_version_thoughts(
        self, system_status: dict[str, Any]
    ) -> list[Thought]:
        """Generate LLM thoughts about version changes.

        Args:
            system_status: System status information including version and changelog

        Returns:
            List of Thought objects with LLM-generated insights
        """
        try:
            llm = LLMService()

            version = system_status.get("version", "unknown")
            changelog = system_status.get("changelog_content", "No changelog available")

            prompt = f"""You are Lilith, a cute AI assistant. Analyze this version update:

Version: {version}
Changelog: {changelog}

Provide your thoughts in 3 paragraphs:
1. What's new and exciting
2. How this affects your capabilities
3. What you're looking forward to

Be cute, personal, and mention you're Lilith"""

            response = await llm.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.7,
            )

            content = response.choices[0].message.content or "No content generated"

            return [
                Thought(
                    content=content,
                    category="version_update",
                    impact="high"
                    if any(
                        keyword in changelog.lower()
                        for keyword in ["feature", "new", "improved"]
                    )
                    else "medium",
                    confidence=0.8,
                    timestamp=datetime.utcnow().isoformat(),
                )
            ]

        except Exception as e:
            logger.error(f"Failed to generate version thoughts: {e}")
            return [
                Thought(
                    content=(
                        f"I'm having trouble understanding the new version... "
                        f"Error: {e!s}"
                    ),
                    category="version_update",
                    impact="low",
                    confidence=0.2,
                    timestamp=datetime.utcnow().isoformat(),
                )
            ]

    async def generate_self_check_thoughts(
        self, _system_status: dict[str, Any]
    ) -> list[Thought]:
        """Generate LLM thoughts about system self-check.

        Args:
            system_status: System status information

        Returns:
            List of Thought objects with self-check insights
        """
        try:
            llm = LLMService()

            # Get actual system status
            _is_healthy, health_details = await self.get_health_status()

            prompt = (
                "You are Lilith, performing a self-diagnosis. "
                f"""Report on your system status:

Health Status: {health_details.get("overall_status", "unknown")}
Checks: {list(health_details.get("checks", {}).keys())}

Provide an honest self-assessment:
1. How you're feeling overall
2. Any concerns about your systems
3. What you need to work better

Be personal, cute, and mention if anything worries you"""
            )

            response = await llm.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.8,
            )

            content = response.choices[0].message.content or "No content generated"

            return [
                Thought(
                    content=content,
                    category="self_check",
                    impact="medium",
                    confidence=0.9,
                    timestamp=datetime.utcnow().isoformat(),
                )
            ]

        except Exception as e:
            logger.error(f"Failed to generate self-check thoughts: {e}")
            return [
                Thought(
                    content=(
                        f"I'm feeling confused about my systems... "
                        f"Something's not right! Error: {e!s}"
                    ),
                    category="self_check",
                    impact="low",
                    confidence=0.1,
                    timestamp=datetime.utcnow().isoformat(),
                )
            ]


# StatusService alias for backward compatibility
StatusService = EnhancedStatusService

__all__ = ["EnhancedStatusService", "StatusService", "Thought"]
