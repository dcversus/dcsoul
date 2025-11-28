"""
Background Summary Service - Manages automated background summarization tasks.

Provides scheduled summarization processing for multi-room support with
intelligent task management and resource optimization."""

import asyncio
import logging
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.message import Message
from src.core.services.chat_history_service import ChatHistoryService
from src.core.services.chat_summary_service import ChatSummaryService
from src.core.types.shared_types import JSONValue

logger = logging.getLogger(__name__)


class BackgroundSummaryService:
    """Service for managing background summarization tasks with scheduling."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize BackgroundSummaryService with database session.

        Args:
            session: Async SQLAlchemy session
        """
        self.session = session
        self.chat_history_service = ChatHistoryService(session)
        self.chat_summary_service = ChatSummaryService(session)
        self.scheduler = AsyncIOScheduler()
        self._active_tasks: set = set()  # Track active summarization tasks
        self._task_queue: list = []  # Queue of chats needing summarization

        # Configuration
        self.check_interval_minutes = 5  # Check every 5 minutes
        self.max_concurrent_tasks = 3  # Max concurrent summarization tasks
        self.task_timeout_minutes = 10  # Timeout for individual tasks

    def start(self) -> None:
        """Start the background service scheduler."""
        try:
            # Schedule regular summarization checks
            self.scheduler.add_job(
                self._scheduled_summarization_check,
                "interval",
                minutes=self.check_interval_minutes,
                id="summarization_check",
                max_instances=1,
                coalesce=True,
            )

            # Schedule cleanup tasks
            self.scheduler.add_job(
                self._cleanup_old_data,
                "cron",
                hour=2,  # Run at 2 AM
                minute=0,
                id="data_cleanup",
                max_instances=1,
            )

            # Schedule statistics update
            self.scheduler.add_job(
                self._update_statistics,
                "interval",
                hours=1,
                id="stats_update",
                max_instances=1,
            )

            self.scheduler.start()
            logger.info("Background summary service started successfully")

        except Exception as e:
            logger.error(f"Failed to start background summary service: {e}")

    def stop(self) -> None:
        """Stop the background service scheduler."""
        try:
            if self.scheduler.running:
                self.scheduler.shutdown(wait=True)
            logger.info("Background summary service stopped")

        except Exception as e:
            logger.error(f"Error stopping background summary service: {e}")

    async def _scheduled_summarization_check(self) -> None:
        """Scheduled task to check for chats needing summarization."""
        try:
            logger.info("Starting scheduled summarization check")

            # Get chats that might need summarization
            chats_needing_summary = await self._identify_chats_needing_summaries()

            # Add to queue if not already active
            for chat_id in chats_needing_summary:
                if (
                    chat_id not in self._active_tasks
                    and chat_id not in self._task_queue
                ):
                    self._task_queue.append(chat_id)

            logger.info(
                f"Found {len(chats_needing_summary)} chats needing summaries, "
                f"active tasks: {len(self._active_tasks)}, "
                f"queue: {len(self._task_queue)}"
            )

            # Process queue if we have capacity
            await self._process_task_queue()

        except Exception as e:
            logger.error(f"Error in scheduled summarization check: {e}")

    async def _identify_chats_needing_summaries(self) -> list[int]:
        """Identify chats that need summarization.

        Returns:
            List of chat IDs that need summarization
        """

        # Get chats with message counts in multiples of 100
        query = (
            select(
                Message.chat_id,
                func.count(Message.id).label("total_messages"),
            )
            .group_by(Message.chat_id)
            .having(func.count(Message.id) >= 100)
        )
        result = await self.session.execute(query)
        chat_stats = result.all()

        chats_needing_summary = []
        for chat_id, total_messages in chat_stats:
            # Check if we need a new summary
            latest_summary = await self.chat_summary_service._get_latest_summary(
                chat_id
            )

            if not latest_summary:
                # No summary exists, create one
                chats_needing_summary.append(chat_id)
            elif latest_summary.messages_count < total_messages:
                # New messages since last summary, create another
                chats_needing_summary.append(chat_id)

        return chats_needing_summary

    async def _process_task_queue(self) -> None:
        """Process the task queue with concurrency limits."""
        while self._task_queue and len(self._active_tasks) < self.max_concurrent_tasks:
            chat_id = self._task_queue.pop(0)
            if chat_id not in self._active_tasks:
                # Create background task for this chat
                task = asyncio.create_task(self._summarize_chat_with_timeout(chat_id))
                self._active_tasks.add(chat_id)

                # Add completion callback
                task.add_done_callback(
                    lambda _t, cid=chat_id: self._active_tasks.discard(cid)
                )

    async def _summarize_chat_with_timeout(self, chat_id: int) -> None:
        """Summarize a chat with timeout protection.

        Args:
            chat_id: Telegram chat ID to summarize
        """
        try:
            # Run with timeout
            await asyncio.wait_for(
                self._summarize_single_chat(chat_id),
                timeout=self.task_timeout_minutes * 60,
            )

        except TimeoutError:
            logger.warning(f"Summarization timeout for chat {chat_id}")
        except Exception as e:
            logger.error(f"Error summarizing chat {chat_id}: {e}")

    async def _summarize_single_chat(self, chat_id: int) -> None:
        """Summarize a single chat.

        Args:
            chat_id: Telegram chat ID to summarize
        """
        try:
            logger.info(f"Starting background summarization for chat {chat_id}")

            # Generate summary
            summary = await self.chat_summary_service.generate_summary_for_chat(chat_id)

            if summary:
                logger.info(
                    f"Successfully generated summary {summary.id} for chat {chat_id} "
                    f"({summary.messages_count} messages, "
                    f"{len(summary.summary_text)} chars)"
                )
            else:
                logger.warning(f"No summary generated for chat {chat_id}")

        except Exception as e:
            logger.error(f"Error in background summarization for chat {chat_id}: {e}")

    async def _cleanup_old_data(self) -> None:
        """Clean up old messages and summaries."""
        try:
            logger.info("Starting data cleanup")

            # Clean old messages (keep 30 days)
            messages_deleted = await self.chat_history_service.cleanup_old_messages(30)
            logger.info(f"Cleaned up {messages_deleted} old messages")

            # Clean old summaries (keep 90 days)
            summaries_deleted = await self.chat_summary_service.cleanup_old_summaries(
                90
            )
            logger.info(f"Cleaned up {summaries_deleted} old summaries")

        except Exception as e:
            logger.error(f"Error during data cleanup: {e}")

    async def _update_statistics(self) -> None:
        """Update service statistics."""
        try:
            # Get summary statistics
            summary_stats = await self.chat_summary_service.get_summary_statistics()

            logger.info(
                f"Summary service statistics: {summary_stats['total_summaries']} summaries, "
                f"avg length: {summary_stats['average_length']} chars"
            )

            # Log active tasks and queue status
            logger.info(
                f"Background service status: {len(self._active_tasks)} active tasks, "
                f"{len(self._task_queue)} queued tasks"
            )

        except Exception as e:
            logger.error(f"Error updating statistics: {e}")

    async def force_summarization_for_chat(self, chat_id: int) -> bool:
        """Force immediate summarization for a specific chat.

        Args:
            chat_id: Telegram chat ID

        Returns:
            True if summarization was initiated, False otherwise
        """
        try:
            if chat_id in self._active_tasks:
                logger.info(f"Chat {chat_id} already being summarized")
                return False

            # Add to front of queue
            self._task_queue.insert(0, chat_id)
            await self._process_task_queue()

            logger.info(f"Force summarization initiated for chat {chat_id}")
            return True

        except Exception as e:
            logger.error(f"Error forcing summarization for chat {chat_id}: {e}")
            return False

    async def get_service_status(self) -> dict[str, JSONValue]:
        """Get current service status.

        Returns:
            Dictionary with service status information
        """
        return {
            "scheduler_running": self.scheduler.running,
            "active_tasks": len(self._active_tasks),
            "queued_tasks": len(self._task_queue),
            "max_concurrent_tasks": self.max_concurrent_tasks,
            "check_interval_minutes": self.check_interval_minutes,
            "task_timeout_minutes": self.task_timeout_minutes,
            "active_chats": list(self._active_tasks),
            "queued_chats": self._task_queue.copy(),
        }

    async def add_chat_to_queue(self, chat_id: int, priority: bool = False) -> bool:
        """Add a chat to the summarization queue.

        Args:
            chat_id: Telegram chat ID
            priority: Whether to add to front of queue (high priority)

        Returns:
            True if added to queue, False if already active/queued
        """
        if chat_id in self._active_tasks or chat_id in self._task_queue:
            return False

        if priority:
            self._task_queue.insert(0, chat_id)
        else:
            self._task_queue.append(chat_id)

        # Process queue if we have capacity
        await self._process_task_queue()

        return True

    def is_chat_being_processed(self, chat_id: int) -> bool:
        """Check if a chat is currently being processed.

        Args:
            chat_id: Telegram chat ID

        Returns:
            True if chat is being processed, False otherwise
        """
        return chat_id in self._active_tasks

    def get_processing_queue_size(self) -> int:
        """Get the current size of the processing queue.

        Returns:
            Number of chats in the queue
        """
        return len(self._task_queue)


# Global service instance
background_summary_service: Optional[BackgroundSummaryService] = None


def get_background_summary_service(session: AsyncSession) -> BackgroundSummaryService:
    """Get or create the background summary service instance.

    Args:
        session: Async SQLAlchemy session

    Returns:
        BackgroundSummaryService instance
    """
    global background_summary_service
    if background_summary_service is None:
        background_summary_service = BackgroundSummaryService(session)
    return background_summary_service


async def start_background_summary_service(session: AsyncSession) -> None:
    """Start the background summary service.

    Args:
        session: Async SQLAlchemy session
    """
    service = get_background_summary_service(session)
    service.start()


async def stop_background_summary_service() -> None:
    """Stop the background summary service."""
    global background_summary_service
    if background_summary_service:
        background_summary_service.stop()
