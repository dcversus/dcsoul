"""
Token Tracking Service for LLM Usage

Centralized service for tracking token usage across all LLM calls.
Stores data in PostgreSQL for all-time tracking and Redis for session counters.
"""

import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.services.redis_service import get_redis_client

logger = logging.getLogger(__name__)


class TokenTrackingService:
    """Service for tracking LLM token usage across all modules."""

    def __init__(self, session: Optional[AsyncSession] = None):
        """Initialize token tracking service.

        Args:
            session: Optional database session for tracking
        """
        self.session = session
        self.redis_service = get_redis_client()

    async def track_llm_usage(
        self,
        service_name: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        model: str,
        method_name: Optional[str] = None,
        user_id: Optional[int] = None,
        chat_id: Optional[int] = None,
        success: bool = True,
        error_message: Optional[str] = None,
    ) -> None:
        """Track LLM token usage.

        Args:
            service_name: Name of service/module making the call
            prompt_tokens: Number of prompt tokens
            completion_tokens: Number of completion tokens
            total_tokens: Total tokens used
            model: Model used (e.g., 'gpt-4o-mini')
            method_name: Optional method name within service
            user_id: Optional user ID
            chat_id: Optional chat ID
            success: Whether the call succeeded
            error_message: Optional error message if failed
        """
        try:
            # Write to database (if session available)
            if self.session:
                await self._write_to_database(
                    service_name=service_name,
                    method_name=method_name,
                    user_id=user_id,
                    chat_id=chat_id,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    model=model,
                    success=success,
                    error_message=error_message,
                )

            # Update Redis session counters
            await self._update_redis_counters(
                service_name=service_name,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            )

        except Exception as e:
            logger.error(f"Failed to track LLM usage: {e}", exc_info=True)

    async def _write_to_database(
        self,
        service_name: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        model: str,
        method_name: Optional[str] = None,
        user_id: Optional[int] = None,
        chat_id: Optional[int] = None,
        success: bool = True,
        error_message: Optional[str] = None,
    ) -> None:
        """Write token usage to database."""
        if not self.session:
            return

        try:
            await self.session.execute(
                text("""
                    INSERT INTO llm_usage (
                        service_name, method_name, user_id, chat_id,
                        prompt_tokens, completion_tokens, total_tokens,
                        model, success, error_message, timestamp
                    ) VALUES (
                        :service_name, :method_name, :user_id, :chat_id,
                        :prompt_tokens, :completion_tokens, :total_tokens,
                        :model, :success, :error_message, :timestamp
                    )
                """),
                {
                    "service_name": service_name,
                    "method_name": method_name,
                    "user_id": user_id,
                    "chat_id": chat_id,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "model": model,
                    "success": success,
                    "error_message": error_message,
                    "timestamp": datetime.utcnow(),
                },
            )
            await self.session.commit()
        except Exception as e:
            logger.error(f"Failed to write token usage to database: {e}")
            await self.session.rollback()

    async def _update_redis_counters(
        self,
        service_name: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
    ) -> None:
        """Update Redis session counters."""
        if not self.redis_service.redis:
            return

        try:
            # Increment total session tokens
            await self.redis_service.incrby("llm:session:tokens:total", total_tokens)

            # Increment per-module session tokens
            module_key = f"llm:session:tokens:{service_name}"
            await self.redis_service.incrby(module_key, total_tokens)

            # Also track prompt/completion separately
            await self.redis_service.incrby(
                f"llm:session:tokens:{service_name}:prompt", prompt_tokens
            )
            await self.redis_service.incrby(
                f"llm:session:tokens:{service_name}:completion", completion_tokens
            )

        except Exception as e:
            logger.error(f"Failed to update Redis counters: {e}")

    async def init_session_counters(self) -> None:
        """Initialize session counters on server startup."""
        if not self.redis_service.redis:
            logger.warning("Redis not available, session counters will not be tracked")
            return

        try:
            # Set session start time
            await self.redis_service.set(
                "llm:session:start_time",
                datetime.utcnow().isoformat(),
            )

            # Reset all session counters to 0
            counters = [
                "llm:session:tokens:total",
                "llm:session:tokens:llm_service",
                "llm:session:tokens:emotional_analysis",
                "llm:session:tokens:memory_implicator",
                "llm:session:tokens:chat_summary",
                "llm:session:tokens:crypto_thoughts",
                "llm:session:tokens:search",
                "llm:session:tokens:joke_generation",
                "llm:session:tokens:embeddings",
                "llm:session:tokens:reminder",
                "llm:session:tokens:memory_operations",
            ]

            for counter in counters:
                await self.redis_service.set(counter, "0")
                await self.redis_service.set(f"{counter}:prompt", "0")
                await self.redis_service.set(f"{counter}:completion", "0")

            logger.info("Initialized LLM token tracking session counters")

        except Exception as e:
            logger.error(f"Failed to initialize session counters: {e}")

    async def get_session_totals(self) -> dict:
        """Get token usage totals for current session.

        Returns:
            dict with session token stats
        """
        if not self.redis_service.redis:
            return {"total": 0, "start_time": None, "uptime_hours": 0, "by_module": {}}

        try:
            # Get session start time
            start_time_str = await self.redis_service.get("llm:session:start_time")
            start_time = None
            uptime_hours = 0

            if start_time_str:
                start_time = datetime.fromisoformat(start_time_str)
                uptime_hours = (datetime.utcnow() - start_time).total_seconds() / 3600

            # Get total session tokens
            total = await self.redis_service.get("llm:session:tokens:total") or "0"

            # Get per-module breakdown
            modules = [
                "llm_service",
                "emotional_analysis",
                "memory_implicator",
                "chat_summary",
                "crypto_thoughts",
                "search",
                "joke_generation",
                "embeddings",
                "reminder",
                "memory_operations",
            ]

            by_module = {}
            for module in modules:
                count = (
                    await self.redis_service.get(f"llm:session:tokens:{module}") or "0"
                )
                by_module[module] = int(count)

            return {
                "total": int(total),
                "start_time": start_time.isoformat() if start_time else None,
                "uptime_hours": round(uptime_hours, 2),
                "by_module": by_module,
            }

        except Exception as e:
            logger.error(f"Failed to get session totals: {e}")
            return {"total": 0, "start_time": None, "uptime_hours": 0, "by_module": {}}

    async def get_all_time_totals(self) -> dict:
        """Get all-time token usage totals from database.

        Returns:
            dict with all-time token stats
        """
        if not self.session:
            return {"total": 0, "by_module": {}}

        try:
            # Get total tokens ever
            result = await self.session.execute(
                text("SELECT SUM(total_tokens) FROM llm_usage WHERE success = true")
            )
            total = result.scalar() or 0

            # Get per-module breakdown
            result = await self.session.execute(
                text("""
                    SELECT service_name, SUM(total_tokens) as total
                    FROM llm_usage
                    WHERE success = true
                    GROUP BY service_name
                """)
            )

            by_module = {row[0]: int(row[1]) for row in result.fetchall()}

            return {
                "total": int(total),
                "by_module": by_module,
            }

        except Exception as e:
            logger.error(f"Failed to get all-time totals: {e}")
            return {"total": 0, "by_module": {}}


# Singleton instance
_token_tracking_service: Optional[TokenTrackingService] = None


def get_token_tracking_service(
    session: Optional[AsyncSession] = None,
) -> TokenTrackingService:
    """Get or create global token tracking service instance.

    Args:
        session: Optional database session for tracking

    Returns:
        TokenTrackingService instance
    """
    global _token_tracking_service
    if _token_tracking_service is None or session is not None:
        _token_tracking_service = TokenTrackingService(session)
    return _token_tracking_service
