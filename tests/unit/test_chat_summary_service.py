"""
Unit tests for ChatSummaryService.

Tests automatic summarization every 100 messages with context
preservation and multi-room support.
"""

import contextlib
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.models.chat_summary import ChatSummary
from src.core.models.message import Message
from src.core.models.user import User
from src.core.services.chat_summary_service import (
    ChatSummaryService,
    background_summarization_task,
    get_chat_summary_service,
)


@pytest.fixture
async def mock_session():
    """Create a mock database session."""
    return AsyncMock()


@pytest.fixture
async def chat_summary_service(mock_session):
    """Create ChatSummaryService instance with mocked session."""
    with patch("src.core.services.chat_summary_service.LLMService"):
        return ChatSummaryService(mock_session)


@pytest.fixture
async def sample_message():
    """Create a sample message for testing."""
    return Message(
        id=1,
        user_id=1,
        chat_id=1001,
        message_id=1001,
        text="Hello world!",
        message_type="text",
        timestamp=datetime.now(timezone.utc),
    )


@pytest.fixture
async def sample_summary():
    """Create a sample summary for testing."""
    return ChatSummary(
        id=1,
        chat_id=1001,
        summary_text="Test summary content",
        messages_count=100,
        period_start=datetime.now(timezone.utc) - timedelta(hours=1),
        period_end=datetime.now(timezone.utc),
        generated_at=datetime.now(timezone.utc),
        llm_model="gpt-4o-mini",
        sequence_number=1,
    )


class TestChatSummaryService:
    """Test cases for ChatSummaryService."""

    @pytest.mark.asyncio
    async def test_init(self, mock_session):
        """Test ChatSummaryService initialization."""
        with patch("src.core.services.chat_summary_service.LLMService"):
            service = ChatSummaryService(mock_session)
            assert service.session == mock_session
            assert service.llm_service is not None
            assert "Create a comprehensive summary" in service._summarization_prompt

    @pytest.mark.asyncio
    async def test_generate_summary_for_chat_insufficient_messages(
        self, chat_summary_service, mock_session
    ):
        """Test that summarization is not triggered with insufficient messages."""
        with patch.object(
            chat_summary_service, "_get_chat_message_count", return_value=50
        ):
            summary = await chat_summary_service.generate_summary_for_chat(chat_id=1001)

            assert summary is None

    @pytest.mark.asyncio
    async def test_generate_summary_for_chat_enough_messages(
        self, chat_summary_service, mock_session, sample_message, sample_summary
    ):
        """Test successful summary generation with sufficient messages."""
        with (
            patch.object(
                chat_summary_service, "_get_chat_message_count", return_value=100
            ),
            patch.object(
                chat_summary_service,
                "_get_messages_for_summary",
                return_value=[sample_message],
            ),
            patch.object(
                chat_summary_service, "_get_latest_summary", return_value=None
            ),
            patch.object(
                chat_summary_service,
                "_generate_summary_content",
                return_value="Generated summary",
            ),
        ):
            # Mock database operations
            mock_session.add.return_value = None
            mock_session.commit.return_value = None
            mock_session.refresh.return_value = None

            summary = await chat_summary_service.generate_summary_for_chat(chat_id=1001)

            assert summary is not None
            assert summary.chat_id == 1001
            assert summary.summary_text == "Generated summary"
            assert summary.messages_count == 100
            mock_session.add.assert_called_once()
            mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_summary_force(self, chat_summary_service, mock_session):
        """Test forced summary generation regardless of message count."""
        with (
            patch.object(
                chat_summary_service, "_get_chat_message_count", return_value=50
            ),
            patch.object(
                chat_summary_service, "_get_messages_for_summary", return_value=[]
            ),
            patch.object(
                chat_summary_service,
                "_generate_summary_content",
                return_value="Forced summary",
            ),
        ):
            mock_session.add.return_value = None
            mock_session.commit.return_value = None
            mock_session.refresh.return_value = None

            summary = await chat_summary_service.generate_summary_for_chat(
                chat_id=1001, force=True
            )

            # Should proceed despite insufficient messages due to force=True
            assert summary is not None

    @pytest.mark.asyncio
    async def test_generate_summary_already_exists(
        self, chat_summary_service, mock_session, sample_summary
    ):
        """Test that summary is not regenerated if already exists for message count."""
        with (
            patch.object(
                chat_summary_service, "_get_chat_message_count", return_value=100
            ),
            patch.object(
                chat_summary_service, "_get_latest_summary", return_value=sample_summary
            ),
        ):
            summary = await chat_summary_service.generate_summary_for_chat(chat_id=1001)

            # Should return existing summary
            assert summary == sample_summary
            mock_session.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_messages_for_summary(
        self, chat_summary_service, mock_session, sample_message
    ):
        """Test getting messages for summarization."""
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [sample_message]
        mock_session.execute.return_value = mock_result

        messages = await chat_summary_service._get_messages_for_summary(
            chat_id=1001, limit=100
        )

        assert len(messages) == 1
        assert messages[0].text == "Hello world!"

    @pytest.mark.asyncio
    async def test_get_latest_summary_none(self, chat_summary_service, mock_session):
        """Test getting latest summary when none exists."""
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        summary = await chat_summary_service._get_latest_summary(chat_id=1001)

        assert summary is None

    @pytest.mark.asyncio
    async def test_get_latest_summary_exists(
        self, chat_summary_service, mock_session, sample_summary
    ):
        """Test getting latest summary when one exists."""
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = sample_summary
        mock_session.execute.return_value = mock_result

        summary = await chat_summary_service._get_latest_summary(chat_id=1001)

        assert summary == sample_summary

    @pytest.mark.asyncio
    async def test_generate_summary_content(self, chat_summary_service, sample_message):
        """Test generating summary content using LLM."""
        # Mock LLM service response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "AI-generated summary content"

        chat_summary_service.llm_service.client.chat.completions.create = AsyncMock(
            return_value=mock_response
        )

        # Mock user info
        with patch.object(
            chat_summary_service,
            "_get_user_info",
            return_value={"display_name": "TestUser", "username": "testuser"},
        ):
            summary = await chat_summary_service._generate_summary_content(
                messages=[sample_message], previous_summary=None
            )

            assert summary == "AI-generated summary content"

    @pytest.mark.asyncio
    async def test_generate_summary_content_with_previous_summary(
        self, chat_summary_service, sample_message
    ):
        """Test generating summary content with previous summary for context."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Updated summary with context"

        chat_summary_service.llm_service.client.chat.completions.create = AsyncMock(
            return_value=mock_response
        )

        with patch.object(
            chat_summary_service,
            "_get_user_info",
            return_value={"display_name": "TestUser", "username": "testuser"},
        ):
            summary = await chat_summary_service._generate_summary_content(
                messages=[sample_message], previous_summary="Previous summary content"
            )

            assert summary == "Updated summary with context"

    @pytest.mark.asyncio
    async def test_get_user_info(self, chat_summary_service, mock_session):
        """Test getting user display information."""
        mock_user = User(
            id=1,
            telegram_id=12345,
            username="testuser",
            first_name="Test",
            is_friend=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = mock_user
        mock_session.execute.return_value = mock_result

        user_info = await chat_summary_service._get_user_info(user_id=1)

        assert user_info["display_name"] == "Test"
        assert user_info["username"] == "testuser"
        assert user_info["first_name"] == "Test"

    @pytest.mark.asyncio
    async def test_get_user_info_not_found(self, chat_summary_service, mock_session):
        """Test getting user info when user not found."""
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        user_info = await chat_summary_service._get_user_info(user_id=999)

        assert user_info["display_name"] == "User999"
        assert user_info["username"] == ""
        assert user_info["first_name"] == ""

    @pytest.mark.asyncio
    async def test_get_chat_summaries(
        self, chat_summary_service, mock_session, sample_summary
    ):
        """Test getting recent summaries for a chat."""
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [sample_summary]
        mock_session.execute.return_value = mock_result

        summaries = await chat_summary_service.get_chat_summaries(chat_id=1001, limit=5)

        assert len(summaries) == 1
        assert summaries[0] == sample_summary

    @pytest.mark.asyncio
    async def test_get_all_chat_summaries(self, chat_summary_service, mock_session):
        """Test getting summaries for all chats."""
        # Mock latest summaries query
        mock_latest_result = AsyncMock()
        mock_latest_result.all.return_value = [
            MagicMock(chat_id=1001, max_sequence=1),
            MagicMock(chat_id=1002, max_sequence=1),
        ]
        mock_session.execute.return_value = mock_latest_result

        # Mock actual summaries query
        with patch.object(
            chat_summary_service, "_get_latest_summary"
        ) as mock_get_latest:
            mock_summary1 = MagicMock()
            mock_summary2 = MagicMock()
            mock_get_latest.side_effect = [mock_summary1, mock_summary2]

            summaries = await chat_summary_service.get_all_chat_summaries()

            assert len(summaries) == 2
            assert 1001 in summaries
            assert 1002 in summaries
            assert summaries[1001] == [mock_summary1]
            assert summaries[1002] == [mock_summary2]

    @pytest.mark.asyncio
    async def test_get_chat_context_with_summaries(
        self, chat_summary_service, mock_session, sample_message, sample_summary
    ):
        """Test getting chat context including summaries and recent messages."""
        # Mock summaries
        with patch.object(
            chat_summary_service, "get_chat_summaries", return_value=[sample_summary]
        ):
            # Mock messages after summary period
            mock_message = MagicMock()
            mock_message.to_typed_dict.return_value = {"text": "Recent message"}

            with patch.object(
                chat_summary_service,
                "_get_messages_for_summary",
                return_value=[mock_message],
            ):
                context = await chat_summary_service.get_chat_context_with_summaries(
                    chat_id=1001
                )

                assert context["chat_id"] == 1001
                assert len(context["summaries"]) == 1
                assert len(context["messages"]) == 1
                assert context["context_available"] is True

    @pytest.mark.asyncio
    async def test_cleanup_old_summaries(self, chat_summary_service, mock_session):
        """Test cleaning up old summaries."""
        # Mock count query
        mock_result = AsyncMock()
        mock_result.scalar.return_value = 50
        mock_session.execute.return_value = mock_result

        deleted_count = await chat_summary_service.cleanup_old_summaries(
            days_to_keep=90
        )

        assert deleted_count == 50

    @pytest.mark.asyncio
    async def test_get_summary_statistics(self, chat_summary_service, mock_session):
        """Test getting summary statistics."""
        # Mock statistics queries
        mock_total_result = AsyncMock()
        mock_total_result.scalar.return_value = 10
        mock_avg_result = AsyncMock()
        mock_avg_result.scalar.return_value = 250.5
        mock_recent_result = AsyncMock()
        mock_recent_result.scalar.return_value = datetime.now(timezone.utc)

        mock_session.execute.side_effect = [
            mock_total_result,
            mock_avg_result,
            mock_recent_result,
        ]

        stats = await chat_summary_service.get_summary_statistics(chat_id=1001)

        assert stats["total_summaries"] == 10
        assert stats["average_length"] == 250.5
        assert stats["chat_id"] == 1001
        assert stats["most_recent"] is not None

    def test_get_chat_summary_service_singleton(self, mock_session):
        """Test that get_chat_summary_service returns singleton instance."""
        service1 = get_chat_summary_service(mock_session)
        service2 = get_chat_summary_service(mock_session)

        assert service1 is service2

    @pytest.mark.asyncio
    async def test_error_handling_in_generate_summary(self, chat_summary_service):
        """Test error handling in generate_summary_for_chat method."""
        with patch.object(
            chat_summary_service,
            "_get_chat_message_count",
            side_effect=Exception("Database error"),
        ):
            summary = await chat_summary_service.generate_summary_for_chat(chat_id=1001)

            assert summary is None

    @pytest.mark.asyncio
    async def test_error_handling_in_generate_summary_content(
        self, chat_summary_service
    ):
        """Test error handling in _generate_summary_content method."""
        # Mock LLM service to raise exception
        chat_summary_service.llm_service.client.chat.completions.create = AsyncMock(
            side_effect=Exception("LLM API error")
        )

        summary = await chat_summary_service._generate_summary_content(
            messages=[], previous_summary=None
        )

        assert summary is None

    @pytest.mark.asyncio
    async def test_sequence_number_increment(
        self, chat_summary_service, mock_session, sample_summary
    ):
        """Test that sequence numbers increment correctly."""
        with (
            patch.object(
                chat_summary_service, "_get_chat_message_count", return_value=200
            ),
            patch.object(
                chat_summary_service, "_get_messages_for_summary", return_value=[]
            ),
            patch.object(
                chat_summary_service,
                "_get_latest_summary",
                return_value=sample_summary,
            ),
            patch.object(
                chat_summary_service,
                "_generate_summary_content",
                return_value="New summary",
            ),
        ):
            # Mock database operations
            new_summary = MagicMock()
            new_summary.sequence_number = 2
            with patch.object(
                chat_summary_service,
                "_store_summary",
                return_value=new_summary,
            ):
                summary = await chat_summary_service.generate_summary_for_chat(
                    chat_id=1001
                )

                assert summary.sequence_number == 2


class TestBackgroundSummarizationTask:
    """Test cases for background summarization task."""

    @pytest.mark.asyncio
    async def test_background_summarization_task_runs(self, mock_session):
        """Test that background summarization task runs without errors."""
        with patch(
            "src.core.services.chat_summary_service.ChatSummaryService"
        ) as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service

            # Mock chats needing summaries
            mock_service._identify_chats_needing_summaries.return_value = [1001, 1002]
            mock_service._get_latest_summary.return_value = None
            mock_service.generate_summary_for_chat.return_value = MagicMock()

            # Run for a short time
            with (
                patch("asyncio.sleep", side_effect=StopIteration()),
                contextlib.suppress(StopIteration),
            ):
                await background_summarization_task(mock_session, check_interval=1)

            # Verify that chats were identified and processed
            mock_service._identify_chats_needing_summaries.assert_called()
            mock_service.generate_summary_for_chat.assert_called()

    @pytest.mark.asyncio
    async def test_background_summarization_task_handles_errors(self, mock_session):
        """Test that background task handles errors gracefully."""
        with patch(
            "src.core.services.chat_summary_service.ChatSummaryService"
        ) as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service

            # Mock error in identifying chats
            mock_service._identify_chats_needing_summaries.side_effect = Exception(
                "Database error"
            )

            # Run for a short time
            with (
                patch("asyncio.sleep", side_effect=StopIteration()),
                contextlib.suppress(StopIteration),
            ):
                await background_summarization_task(mock_session, check_interval=1)

            # Should handle error without crashing
            # If we reach here, error was handled - test passes
            # No additional assertion needed as successful completion indicates error handling

    @pytest.mark.asyncio
    async def test_background_summarization_task_skips_existing_summaries(
        self, mock_session
    ):
        """Test that background task skips chats with existing summaries."""
        with patch(
            "src.core.services.chat_summary_service.ChatSummaryService"
        ) as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service

            # Mock chat with existing summary
            mock_summary = MagicMock()
            mock_summary.messages_count = 100
            mock_service._identify_chats_needing_summaries.return_value = [1001]
            mock_service._get_latest_summary.return_value = mock_summary

            # Run for a short time
            with (
                patch("asyncio.sleep", side_effect=StopIteration()),
                contextlib.suppress(StopIteration),
            ):
                await background_summarization_task(mock_session, check_interval=1)

            # Should not generate new summary since existing one covers message count
            mock_service.generate_summary_for_chat.assert_not_called()
