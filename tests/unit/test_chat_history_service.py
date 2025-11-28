"""
Unit tests for ChatHistoryService.

Tests multi-room chat history management with persistent storage
and automatic summarization triggering.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.models.message import Message
from src.core.models.user import User
from src.core.services.chat_history_service import (
    ChatHistoryService,
    get_chat_history_service,
)


@pytest.fixture
async def mock_session():
    """Create a mock database session."""
    return AsyncMock()


@pytest.fixture
async def chat_history_service(mock_session):
    """Create ChatHistoryService instance with mocked session."""
    with patch("src.core.services.chat_history_service.LLMService"):
        return ChatHistoryService(mock_session)


@pytest.fixture
async def sample_user():
    """Create a sample user for testing."""
    return User(
        id=1,
        telegram_id=12345,
        is_friend=False,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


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


class TestChatHistoryService:
    """Test cases for ChatHistoryService."""

    @pytest.mark.asyncio
    async def test_init(self, mock_session):
        """Test ChatHistoryService initialization."""
        with patch("src.core.services.chat_history_service.LLMService"):
            service = ChatHistoryService(mock_session)
            assert service.session == mock_session
            assert service.llm_service is not None
            assert "Analyze this conversation" in service._summarization_prompt_template

    @pytest.mark.asyncio
    async def test_get_chat_history_empty(self, chat_history_service, mock_session):
        """Test getting chat history when no messages exist."""
        # Mock database query to return empty result
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        history = await chat_history_service.get_chat_history(chat_id=1001, limit=50)

        assert history["chat_id"] == 1001
        assert history["messages"] == []
        assert history["summaries"] == []
        assert history["total_messages"] == 0

    @pytest.mark.asyncio
    async def test_get_chat_history_with_messages(
        self, chat_history_service, mock_session, sample_message
    ):
        """Test getting chat history with existing messages."""
        # Mock database query to return messages
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [sample_message]
        mock_session.execute.return_value = mock_result

        history = await chat_history_service.get_chat_history(chat_id=1001, limit=50)

        assert history["chat_id"] == 1001
        assert len(history["messages"]) == 1
        assert history["messages"][0]["text"] == "Hello world!"
        assert history["total_messages"] == 0  # Stats query mocked to return 0

    @pytest.mark.asyncio
    async def test_add_message_new_user(self, chat_history_service, mock_session):
        """Test adding a message from a new user."""
        # Mock user not found
        mock_session.execute.return_value.scalar_one_or_none.return_value = None

        # Mock user creation
        User(
            id=1,
            telegram_id=12345,
            is_friend=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        mock_session.add.return_value = None
        mock_session.flush.return_value = None

        with (
            patch.object(chat_history_service, "_get_or_create_user", return_value=1),
            patch.object(
                chat_history_service, "_get_chat_message_count", return_value=1
            ),
            patch("asyncio.create_task"),
        ):  # Mock background task
            message = await chat_history_service.add_message(
                user_id=12345,
                chat_id=1001,
                message_id=1001,
                text="Test message",
            )

            assert message.user_id == 1
            assert message.chat_id == 1001
            assert message.text == "Test message"
            mock_session.add.assert_called()
            mock_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_add_message_triggers_summarization(
        self, chat_history_service, mock_session
    ):
        """Test that adding a message triggers summarization at 100 messages."""
        # Mock existing user
        with (
            patch.object(chat_history_service, "_get_or_create_user", return_value=1),
            patch.object(
                chat_history_service, "_get_chat_message_count", return_value=100
            ),
            patch("asyncio.create_task") as mock_create_task,
        ):
            await chat_history_service.add_message(
                user_id=12345,
                chat_id=1001,
                message_id=1001,
                text="Test message",
            )

            # Should trigger background summarization
            mock_create_task.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_message_no_summarization(
        self, chat_history_service, mock_session
    ):
        """Test that adding a message doesn't trigger summarization before 100 messages."""
        # Mock existing user
        with (
            patch.object(chat_history_service, "_get_or_create_user", return_value=1),
            patch.object(
                chat_history_service, "_get_chat_message_count", return_value=50
            ),
            patch("asyncio.create_task") as mock_create_task,
        ):
            await chat_history_service.add_message(
                user_id=12345,
                chat_id=1001,
                message_id=1001,
                text="Test message",
            )

            # Should not trigger background summarization
            mock_create_task.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_or_create_user_existing(
        self, chat_history_service, mock_session
    ):
        """Test getting an existing user."""
        # Mock user found
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = 42
        mock_session.execute.return_value = mock_result

        user_id = await chat_history_service._get_or_create_user(telegram_id=12345)

        assert user_id == 42
        mock_session.add.assert_not_called()  # Should not create new user

    @pytest.mark.asyncio
    async def test_get_or_create_user_new(self, chat_history_service, mock_session):
        """Test creating a new user."""
        # Mock user not found
        mock_result = AsyncMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        # Mock user creation
        mock_session.flush.return_value = None
        mock_session.add.return_value = None

        # We need to mock the User object creation and get its id
        with patch("src.core.models.user.User") as mock_user_class:
            mock_user = MagicMock()
            mock_user.id = 42
            mock_user_class.return_value = mock_user

            user_id = await chat_history_service._get_or_create_user(telegram_id=12345)

            assert user_id == 42
            mock_session.add.assert_called_once()
            mock_session.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_chat_stats(self, chat_history_service, mock_session):
        """Test getting chat statistics."""
        # Mock count queries
        mock_count_result = AsyncMock()
        mock_count_result.scalar.return_value = 150
        mock_session.execute.return_value = mock_count_result

        stats = await chat_history_service._get_chat_stats(chat_id=1001)

        assert stats["total_messages"] == 150
        assert stats["active_participants"] == []

    @pytest.mark.asyncio
    async def test_summarize_chat_no_messages(self, chat_history_service):
        """Test summarizing a chat with no messages."""
        with patch.object(
            chat_history_service, "_get_messages_for_summary", return_value=[]
        ):
            summary = await chat_history_service._summarize_chat(chat_id=1001)

            assert summary is None

    @pytest.mark.asyncio
    async def test_summarize_chat_with_messages(
        self, chat_history_service, sample_message
    ):
        """Test summarizing a chat with messages."""
        with (
            patch.object(
                chat_history_service,
                "_get_messages_for_summary",
                return_value=[sample_message],
            ),
            patch.object(
                chat_history_service, "_get_latest_summary", return_value=None
            ),
            patch.object(
                chat_history_service,
                "_generate_summary_content",
                return_value="Test summary",
            ),
            patch.object(chat_history_service, "_store_summary") as mock_store,
        ):
            summary = await chat_history_service._summarize_chat(chat_id=1001)

            assert summary == "Test summary"
            mock_store.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_summary_content(self, chat_history_service, sample_message):
        """Test generating summary content using LLM."""
        # Mock LLM service response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Generated summary content"

        chat_history_service.llm_service.client.chat.completions.create = AsyncMock(
            return_value=mock_response
        )

        # Mock user info
        with patch.object(
            chat_history_service,
            "_get_user_info",
            return_value={"display_name": "TestUser", "username": "testuser"},
        ):
            summary = await chat_history_service._generate_summary_content(
                messages=[sample_message], previous_summary=None
            )

            assert summary == "Generated summary content"

    @pytest.mark.asyncio
    async def test_get_chat_context_for_llm(self, chat_history_service, sample_message):
        """Test getting formatted chat context for LLM consumption."""
        with (
            patch.object(
                chat_history_service,
                "_get_messages_for_summary",
                return_value=[sample_message],
            ),
            patch.object(
                chat_history_service, "_get_latest_summary", return_value=None
            ),
        ):
            context = await chat_history_service.get_chat_context_for_llm(chat_id=1001)

            assert "Recent Messages:" in context
            assert "User1:" in context  # Default user display name

    @pytest.mark.asyncio
    async def test_cleanup_old_messages(self, chat_history_service, mock_session):
        """Test cleaning up old messages."""
        # Mock count query
        mock_result = AsyncMock()
        mock_result.scalar.return_value = 1000
        mock_session.execute.return_value = mock_result

        deleted_count = await chat_history_service.cleanup_old_messages(days_to_keep=30)

        assert deleted_count == 1000

    def test_get_chat_history_service_singleton(self, mock_session):
        """Test that get_chat_history_service returns singleton instance."""
        service1 = get_chat_history_service(mock_session)
        service2 = get_chat_history_service(mock_session)

        assert service1 is service2

    @pytest.mark.asyncio
    async def test_get_chat_history_with_summaries(
        self, chat_history_service, mock_session, sample_message
    ):
        """Test getting chat history with summaries included."""
        # Mock messages
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [sample_message]
        mock_session.execute.return_value = mock_result

        with patch.object(chat_history_service, "_get_chat_summaries", return_value=[]):
            history = await chat_history_service.get_chat_history(
                chat_id=1001, limit=50, include_summaries=True
            )

            assert history["chat_id"] == 1001
            assert len(history["messages"]) == 1
            assert history["summaries"] == []

    @pytest.mark.asyncio
    async def test_add_message_with_metadata(self, chat_history_service, mock_session):
        """Test adding a message with additional metadata."""
        with (
            patch.object(chat_history_service, "_get_or_create_user", return_value=1),
            patch.object(
                chat_history_service, "_get_chat_message_count", return_value=1
            ),
            patch("asyncio.create_task"),
        ):
            message = await chat_history_service.add_message(
                user_id=12345,
                chat_id=1001,
                message_id=1001,
                text="Test message",
                message_type="photo",
                language="en",
            )

            assert message.message_type == "photo"
            assert message.language == "en"

    @pytest.mark.asyncio
    async def test_error_handling_in_summarize_chat(self, chat_history_service):
        """Test error handling in _summarize_chat method."""
        with patch.object(
            chat_history_service,
            "_get_messages_for_summary",
            side_effect=Exception("Database error"),
        ):
            summary = await chat_history_service._summarize_chat(chat_id=1001)

            assert summary is None

    @pytest.mark.asyncio
    async def test_error_handling_in_generate_summary_content(
        self, chat_history_service
    ):
        """Test error handling in _generate_summary_content method."""
        # Mock LLM service to raise exception
        chat_history_service.llm_service.client.chat.completions.create = AsyncMock(
            side_effect=Exception("LLM error")
        )

        summary = await chat_history_service._generate_summary_content(
            messages=[], previous_summary=None
        )

        assert summary is None
