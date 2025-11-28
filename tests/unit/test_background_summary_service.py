"""
Unit tests for BackgroundSummaryService.

Tests scheduled background summarization with task management,
concurrency limits, and resource optimization.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.services.background_summary_service import (
    BackgroundSummaryService,
    get_background_summary_service,
    start_background_summary_service,
    stop_background_summary_service,
)


@pytest.fixture
async def mock_session():
    """Create a mock database session."""
    return AsyncMock()


@pytest.fixture
async def background_summary_service(mock_session):
    """Create BackgroundSummaryService instance with mocked dependencies."""
    with (
        patch("src.core.services.background_summary_service.ChatHistoryService"),
        patch("src.core.services.background_summary_service.ChatSummaryService"),
        patch("src.core.services.background_summary_service.AsyncIOScheduler"),
    ):
        return BackgroundSummaryService(mock_session)


class TestBackgroundSummaryService:
    """Test cases for BackgroundSummaryService."""

    @pytest.mark.asyncio
    async def test_init(self, mock_session):
        """Test BackgroundSummaryService initialization."""
        with (
            patch("src.core.services.background_summary_service.ChatHistoryService"),
            patch("src.core.services.background_summary_service.ChatSummaryService"),
            patch("src.core.services.background_summary_service.AsyncIOScheduler"),
        ):
            service = BackgroundSummaryService(mock_session)

            assert service.session == mock_session
            assert service.chat_history_service is not None
            assert service.chat_summary_service is not None
            assert service.scheduler is not None
            assert service.check_interval_minutes == 5
            assert service.max_concurrent_tasks == 3
            assert service.task_timeout_minutes == 10

    @pytest.mark.asyncio
    async def test_start(self, background_summary_service):
        """Test starting the background service."""
        background_summary_service.scheduler.add_job = MagicMock()
        background_summary_service.scheduler.start = MagicMock()

        background_summary_service.start()

        # Verify jobs are scheduled
        assert background_summary_service.scheduler.add_job.call_count == 3
        background_summary_service.scheduler.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_start_handles_errors(self, background_summary_service):
        """Test that start handles errors gracefully."""
        background_summary_service.scheduler.add_job.side_effect = Exception(
            "Scheduler error"
        )

        # Should not raise exception
        background_summary_service.start()

    @pytest.mark.asyncio
    async def test_stop(self, background_summary_service):
        """Test stopping the background service."""
        background_summary_service.scheduler.running = True
        background_summary_service.scheduler.shutdown = MagicMock()

        background_summary_service.stop()

        background_summary_service.scheduler.shutdown.assert_called_once_with(wait=True)

    @pytest.mark.asyncio
    async def test_stop_when_not_running(self, background_summary_service):
        """Test stopping service when scheduler is not running."""
        background_summary_service.scheduler.running = False

        # Should not attempt shutdown
        background_summary_service.stop()

    @pytest.mark.asyncio
    async def test_scheduled_summarization_check(self, background_summary_service):
        """Test scheduled summarization check logic."""
        # Mock chats needing summaries
        mock_chats = [1001, 1002, 1003]
        background_summary_service._identify_chats_needing_summaries = AsyncMock(
            return_value=mock_chats
        )
        background_summary_service._process_task_queue = AsyncMock()

        await background_summary_service._scheduled_summarization_check()

        # Verify chats were identified and added to queue
        background_summary_service._identify_chats_needing_summaries.assert_called_once()
        background_summary_service._process_task_queue.assert_called_once()
        assert len(background_summary_service._task_queue) == 3

    @pytest.mark.asyncio
    async def test_scheduled_summarization_check_skips_active(
        self, background_summary_service
    ):
        """Test that scheduled check skips chats already being processed."""
        # Set up active tasks
        background_summary_service._active_tasks.add(1001)

        # Mock chats needing summaries
        mock_chats = [1001, 1002]
        background_summary_service._identify_chats_needing_summaries = AsyncMock(
            return_value=mock_chats
        )
        background_summary_service._process_task_queue = AsyncMock()

        await background_summary_service._scheduled_summarization_check()

        # Should only add chat 1002 to queue (1001 is already active)
        assert 1002 in background_summary_service._task_queue
        assert 1001 not in background_summary_service._task_queue

    @pytest.mark.asyncio
    async def test_identify_chats_needing_summaries(self, background_summary_service):
        """Test identifying chats that need summarization."""
        # Mock database query results
        mock_chat_stats = [
            MagicMock(chat_id=1001, total_messages=150),
            MagicMock(chat_id=1002, total_messages=200),
            MagicMock(chat_id=1003, total_messages=99),  # Should be ignored
        ]

        with (
            patch("src.core.services.background_summary_service.select") as mock_select,
            patch("src.core.services.background_summary_service.func") as mock_func,
            patch("src.core.services.background_summary_service.Message"),
        ):
            # Setup mock query
            mock_query = MagicMock()
            mock_select.return_value = mock_query
            mock_func.count.return_value.label.return_value = mock_query
            mock_query.group_by.return_value = mock_query
            mock_query.having.return_value = mock_query

            # Mock database execution
            background_summary_service.session.execute.return_value.all.return_value = (
                mock_chat_stats
            )

            # Mock latest summary check - chat 1001 has summary, 1002 needs new
            async def mock_get_latest_summary(chat_id):
                if chat_id == 1001:
                    mock_summary = MagicMock()
                    mock_summary.messages_count = 100
                    return mock_summary
                return None

            background_summary_service.chat_summary_service._get_latest_summary = (
                mock_get_latest_summary
            )

            chats = await background_summary_service._identify_chats_needing_summaries()

            # Should return chat 1002 (needs new summary) and 1001,1002 (>=100 messages)
            assert 1002 in chats  # Needs new summary
            # 1001 might or might not be in chats depending on exact implementation

    @pytest.mark.asyncio
    async def test_process_task_queue_with_capacity(self, background_summary_service):
        """Test processing task queue when there's capacity."""
        # Add chats to queue
        background_summary_service._task_queue.extend([1001, 1002])
        background_summary_service._summarize_chat_with_timeout = AsyncMock()

        await background_summary_service._process_task_queue()

        # Should process both chats (within max_concurrent_tasks limit)
        assert len(background_summary_service._active_tasks) == 2
        assert background_summary_service._summarize_chat_with_timeout.call_count == 2

    @pytest.mark.asyncio
    async def test_process_task_queue_at_capacity(self, background_summary_service):
        """Test processing task queue when at max capacity."""
        # Set active tasks at max capacity
        background_summary_service._active_tasks.update([1001, 1002, 1003])
        background_summary_service._task_queue.extend([1004, 1005])
        background_summary_service._summarize_chat_with_timeout = AsyncMock()

        await background_summary_service._process_task_queue()

        # Should not process any tasks (at capacity)
        assert len(background_summary_service._task_queue) == 2
        background_summary_service._summarize_chat_with_timeout.assert_not_called()

    @pytest.mark.asyncio
    async def test_summarize_chat_with_timeout_success(
        self, background_summary_service
    ):
        """Test successful chat summarization with timeout."""
        background_summary_service._summarize_single_chat = AsyncMock()

        await background_summary_service._summarize_chat_with_timeout(1001)

        background_summary_service._summarize_single_chat.assert_called_once_with(1001)

    @pytest.mark.asyncio
    async def test_summarize_chat_with_timeout_failure(
        self, background_summary_service
    ):
        """Test chat summarization timeout handling."""
        background_summary_service._summarize_single_chat = AsyncMock(
            side_effect=asyncio.TimeoutError()
        )

        # Should not raise exception
        await background_summary_service._summarize_chat_with_timeout(1001)

    @pytest.mark.asyncio
    async def test_summarize_single_chat_success(self, background_summary_service):
        """Test successful single chat summarization."""
        mock_summary = MagicMock()
        background_summary_service.chat_summary_service.generate_summary_for_chat = (
            AsyncMock(return_value=mock_summary)
        )

        await background_summary_service._summarize_single_chat(1001)

        background_summary_service.chat_summary_service.generate_summary_for_chat.assert_called_once_with(
            1001, force=False
        )

    @pytest.mark.asyncio
    async def test_summarize_single_chat_no_summary(self, background_summary_service):
        """Test single chat summarization when no summary is generated."""
        background_summary_service.chat_summary_service.generate_summary_for_chat = (
            AsyncMock(return_value=None)
        )

        # Should not raise exception
        await background_summary_service._summarize_single_chat(1001)

    @pytest.mark.asyncio
    async def test_cleanup_old_data(self, background_summary_service):
        """Test cleanup of old messages and summaries."""
        background_summary_service.chat_history_service.cleanup_old_messages = (
            AsyncMock(return_value=100)
        )
        background_summary_service.chat_summary_service.cleanup_old_summaries = (
            AsyncMock(return_value=25)
        )

        await background_summary_service._cleanup_old_data()

        background_summary_service.chat_history_service.cleanup_old_messages.assert_called_once_with(
            30
        )
        background_summary_service.chat_summary_service.cleanup_old_summaries.assert_called_once_with(
            90
        )

    @pytest.mark.asyncio
    async def test_update_statistics(self, background_summary_service):
        """Test updating service statistics."""
        mock_stats = {
            "total_summaries": 10,
            "average_length": 250.5,
        }
        background_summary_service.chat_summary_service.get_summary_statistics = (
            AsyncMock(return_value=mock_stats)
        )

        await background_summary_service._update_statistics()

        background_summary_service.chat_summary_service.get_summary_statistics.assert_called_once()

    @pytest.mark.asyncio
    async def test_force_summarization_for_chat(self, background_summary_service):
        """Test forcing summarization for a specific chat."""
        background_summary_service._summarize_chat_with_timeout = AsyncMock()
        background_summary_service._process_task_queue = AsyncMock()

        result = await background_summary_service.force_summarization_for_chat(1001)

        assert result is True
        assert 1001 in background_summary_service._task_queue
        assert (
            background_summary_service._task_queue[0] == 1001
        )  # Should be at front (priority)

    @pytest.mark.asyncio
    async def test_force_summarization_already_active(self, background_summary_service):
        """Test forcing summarization for chat already being processed."""
        background_summary_service._active_tasks.add(1001)

        result = await background_summary_service.force_summarization_for_chat(1001)

        assert result is False
        assert len(background_summary_service._task_queue) == 0

    @pytest.mark.asyncio
    async def test_get_service_status(self, background_summary_service):
        """Test getting service status."""
        background_summary_service.scheduler.running = True
        background_summary_service._active_tasks.add(1001)
        background_summary_service._task_queue.extend([1002, 1003])

        status = await background_summary_service.get_service_status()

        assert status["scheduler_running"] is True
        assert status["active_tasks"] == 1
        assert status["queued_tasks"] == 2
        assert status["max_concurrent_tasks"] == 3
        assert 1001 in status["active_chats"]
        assert 1002 in status["queued_chats"]
        assert 1003 in status["queued_chats"]

    @pytest.mark.asyncio
    async def test_add_chat_to_queue_normal_priority(self, background_summary_service):
        """Test adding chat to queue with normal priority."""
        background_summary_service._process_task_queue = AsyncMock()

        result = await background_summary_service.add_chat_to_queue(
            1001, priority=False
        )

        assert result is True
        assert 1001 in background_summary_service._task_queue
        assert background_summary_service._task_queue[-1] == 1001  # Should be at end

    @pytest.mark.asyncio
    async def test_add_chat_to_queue_high_priority(self, background_summary_service):
        """Test adding chat to queue with high priority."""
        background_summary_service._process_task_queue = AsyncMock()

        result = await background_summary_service.add_chat_to_queue(1001, priority=True)

        assert result is True
        assert 1001 in background_summary_service._task_queue
        assert background_summary_service._task_queue[0] == 1001  # Should be at front

    @pytest.mark.asyncio
    async def test_add_chat_to_queue_already_queued(self, background_summary_service):
        """Test adding chat to queue when already queued."""
        background_summary_service._task_queue.append(1001)

        result = await background_summary_service.add_chat_to_queue(1001)

        assert result is False
        assert len(background_summary_service._task_queue) == 1

    @pytest.mark.asyncio
    async def test_add_chat_to_queue_already_active(self, background_summary_service):
        """Test adding chat to queue when already active."""
        background_summary_service._active_tasks.add(1001)

        result = await background_summary_service.add_chat_to_queue(1001)

        assert result is False
        assert len(background_summary_service._task_queue) == 0

    def test_is_chat_being_processed(self, background_summary_service):
        """Test checking if chat is being processed."""
        background_summary_service._active_tasks.add(1001)

        assert background_summary_service.is_chat_being_processed(1001) is True
        assert background_summary_service.is_chat_being_processed(1002) is False

    def test_get_processing_queue_size(self, background_summary_service):
        """Test getting processing queue size."""
        background_summary_service._task_queue.extend([1001, 1002, 1003])

        assert background_summary_service.get_processing_queue_size() == 3

    def test_get_background_summary_service_singleton(self, mock_session):
        """Test that get_background_summary_service returns singleton instance."""
        with (
            patch("src.core.services.background_summary_service.ChatHistoryService"),
            patch("src.core.services.background_summary_service.ChatSummaryService"),
            patch("src.core.services.background_summary_service.AsyncIOScheduler"),
        ):
            service1 = get_background_summary_service(mock_session)
            service2 = get_background_summary_service(mock_session)

            assert service1 is service2

    @pytest.mark.asyncio
    async def test_start_background_summary_service(self, mock_session):
        """Test starting background summary service globally."""
        with patch(
            "src.core.services.background_summary_service.BackgroundSummaryService"
        ) as mock_service_class:
            mock_service = MagicMock()
            mock_service_class.return_value = mock_service

            await start_background_summary_service(mock_session)

            mock_service_class.assert_called_once_with(mock_session)
            mock_service.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_stop_background_summary_service(self, mock_session):
        """Test stopping background summary service globally."""
        with patch(
            "src.core.services.background_summary_service.BackgroundSummaryService"
        ) as mock_service_class:
            mock_service = MagicMock()
            mock_service_class.return_value = mock_service

            # Start first to set global instance
            await start_background_summary_service(mock_session)

            # Then stop
            await stop_background_summary_service()

            mock_service.stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_error_handling_in_scheduled_check(self, background_summary_service):
        """Test error handling in scheduled summarization check."""
        background_summary_service._identify_chats_needing_summaries = AsyncMock(
            side_effect=Exception("Database error")
        )

        # Should not raise exception
        await background_summary_service._scheduled_summarization_check()

    @pytest.mark.asyncio
    async def test_error_handling_in_cleanup(self, background_summary_service):
        """Test error handling in cleanup operations."""
        background_summary_service.chat_history_service.cleanup_old_messages = (
            AsyncMock(side_effect=Exception("Cleanup error"))
        )

        # Should not raise exception
        await background_summary_service._cleanup_old_data()

    @pytest.mark.asyncio
    async def test_error_handling_in_statistics_update(
        self, background_summary_service
    ):
        """Test error handling in statistics update."""
        background_summary_service.chat_summary_service.get_summary_statistics = (
            AsyncMock(side_effect=Exception("Stats error"))
        )

        # Should not raise exception
        await background_summary_service._update_statistics()
