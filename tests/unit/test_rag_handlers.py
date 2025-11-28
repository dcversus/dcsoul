"""
Unit Tests for RAG Handlers
===========================

Test suite for RAG command handlers including search, knowledge, learn, and analytics commands.
Uses proper mocking and behavioral testing approach focused on user-visible outcomes.
"""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.types import CallbackQuery, Chat, Message, User

from src.api.handlers.rag_handlers import (
    _search_pagination,
    cmd_knowledge,
    cmd_learn,
    cmd_rag_analytics,
    cmd_search,
    create_pagination_keyboard,
    format_search_results,
    get_rag_service,
    handle_search_pagination,
)


class TestRAGHandlers:
    """Test suite for RAG command handlers."""

    @pytest.fixture
    def mock_user(self):
        """Create a mock user for testing."""
        user = MagicMock(spec=User)
        user.id = 123456789
        user.username = "testuser"
        user.first_name = "Test"
        user.last_name = "User"
        return user

    @pytest.fixture
    def mock_chat(self):
        """Create a mock chat for testing."""
        chat = MagicMock(spec=Chat)
        chat.id = 123456789
        chat.type = "private"
        return chat

    @pytest.fixture
    def mock_message(self, mock_user, mock_chat):
        """Create a mock message for testing."""
        message = MagicMock(spec=Message)
        message.from_user = mock_user
        message.chat = mock_chat
        message.text = ""
        message.date = datetime.now()
        message.message_id = 1
        message.reply = AsyncMock()
        return message

    @pytest.fixture
    def mock_callback_query(self, mock_user):
        """Create a mock callback query for testing."""
        callback = MagicMock(spec=CallbackQuery)
        callback.from_user = mock_user
        callback.data = ""
        callback.answer = AsyncMock()
        callback.message = MagicMock()
        callback.message.edit_text = AsyncMock()
        callback.message.delete = AsyncMock()
        return callback

    @pytest.fixture
    def mock_rag_service(self):
        """Create a mock RAG service."""
        service = AsyncMock()
        service.initialize = AsyncMock()
        service.search = AsyncMock(return_value=[])
        service.add_document = AsyncMock(return_value=True)
        service.health_check = AsyncMock(
            return_value={
                "status": "healthy",
                "chromadb_available": True,
                "collection_exists": True,
                "document_count": 100,
            }
        )
        service.initialized = True
        return service

    @pytest.fixture
    def sample_search_results(self):
        """Create sample search results for testing."""
        return [
            {
                "id": "doc1",
                "content": "Python is a high-level programming language with dynamic semantics.",
                "metadata": {"source": "wikipedia", "category": "technology"},
                "distance": 0.1,
            },
            {
                "id": "doc2",
                "content": "Machine learning is a subset of artificial intelligence.",
                "metadata": {"source": "textbook", "category": "ai"},
                "distance": 0.3,
            },
            {
                "id": "doc3",
                "content": "Data structures are ways of organizing and storing data.",
                "metadata": {"source": "lecture", "category": "computer_science"},
                "distance": 0.5,
            },
        ]


class TestSearchCommand(TestRAGHandlers):
    """Test cases for /search command."""

    @pytest.mark.asyncio
    async def test_search_command_empty_query(self, mock_message):
        """Test /search command with empty query shows help."""
        mock_message.text = "/search"

        await cmd_search(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Semantic Search" in call_args[0][0]
        assert "/search your query here" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_search_command_successful(
        self, mock_message, mock_rag_service, sample_search_results
    ):
        """Test /search command with valid query returns results."""
        mock_message.text = "/search Python programming"

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            mock_rag_service.search.return_value = sample_search_results

            await cmd_search(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "Search Results" in response_text
            assert "Python programming" in response_text
            assert "3 found" in response_text
            assert "high-level programming language" in response_text

    @pytest.mark.asyncio
    async def test_search_command_no_results(self, mock_message, mock_rag_service):
        """Test /search command with no results shows appropriate message."""
        mock_message.text = "/search nonexistent topic"
        mock_rag_service.search.return_value = []

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            await cmd_search(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "No Results Found" in response_text
            assert "nonexistent topic" in response_text

    @pytest.mark.asyncio
    async def test_search_command_service_error(self, mock_message, mock_rag_service):
        """Test /search command handles service errors gracefully."""
        mock_message.text = "/search Python"
        mock_rag_service.search.side_effect = Exception("Service unavailable")

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            await cmd_search(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "Search Error" in response_text
            assert "Service unavailable" in response_text

    @pytest.mark.asyncio
    async def test_search_pagination_state_stored(
        self, mock_message, mock_rag_service, sample_search_results
    ):
        """Test that search pagination state is properly stored."""
        mock_message.text = "/search Python"
        mock_message.from_user.id = 123456789

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            mock_rag_service.search.return_value = sample_search_results

            await cmd_search(mock_message)

            # Check pagination state is stored
            assert 123456789 in _search_pagination
            assert _search_pagination[123456789]["query"] == "Python"
            assert _search_pagination[123456789]["results"] == sample_search_results
            assert _search_pagination[123456789]["current_page"] == 1


class TestKnowledgeCommand(TestRAGHandlers):
    """Test cases for /knowledge command."""

    @pytest.mark.asyncio
    async def test_knowledge_command_empty_query(self, mock_message):
        """Test /knowledge command with empty query shows help."""
        mock_message.text = "/knowledge"

        await cmd_knowledge(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "Knowledge Base Query" in call_args[0][0]
        assert "/knowledge your question here" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_knowledge_command_successful(
        self, mock_message, mock_rag_service, sample_search_results
    ):
        """Test /knowledge command with valid query returns information."""
        mock_message.text = "/knowledge What is Python?"

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            mock_rag_service.search.return_value = sample_search_results

            await cmd_knowledge(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "Knowledge Base" in response_text
            assert "What is Python?" in response_text
            assert "Relevant Information" in response_text
            assert "high-level programming language" in response_text

    @pytest.mark.asyncio
    async def test_knowledge_command_no_results(self, mock_message, mock_rag_service):
        """Test /knowledge command with no results shows learning suggestion."""
        mock_message.text = "/knowledge unknown topic"
        mock_rag_service.search.return_value = []

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            await cmd_knowledge(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "No specific information found" in response_text
            assert "/learn to teach me new information" in response_text


class TestLearnCommand(TestRAGHandlers):
    """Test cases for /learn command."""

    @pytest.mark.asyncio
    async def test_learn_command_non_admin(self, mock_message):
        """Test /learn command rejects non-admin users."""
        mock_message.text = "/learn some content"
        mock_message.from_user.id = 999999999  # Non-admin ID

        with patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}):
            await cmd_learn(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            assert "Admin Only" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_learn_command_empty_content(self, mock_message):
        """Test /learn command with empty content shows help."""
        mock_message.text = "/learn"
        mock_message.from_user.id = 123456789  # Admin ID

        with patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}):
            await cmd_learn(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            assert "Learn New Information" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_learn_command_content_too_short(self, mock_message):
        """Test /learn command rejects content that's too short."""
        mock_message.text = "/learn short"
        mock_message.from_user.id = 123456789  # Admin ID

        with patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}):
            await cmd_learn(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            assert "Content Too Short" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_learn_command_successful(self, mock_message, mock_rag_service):
        """Test /learn command successfully adds content."""
        content = "Python is a versatile programming language used for web development, data science, and automation."
        mock_message.text = f"/learn {content}"
        mock_message.from_user.id = 123456789  # Admin ID

        with (
            patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}),
            patch(
                "src.api.handlers.rag_handlers.get_rag_service",
                return_value=mock_rag_service,
            ),
        ):
            mock_rag_service.add_document.return_value = True

            await cmd_learn(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "Successfully Learned" in response_text
            assert "admin_123456789_" in response_text  # Document ID pattern
            assert str(len(content)) in response_text  # Content length
            assert content[:150] in response_text  # Content preview

    @pytest.mark.asyncio
    async def test_learn_command_service_failure(self, mock_message, mock_rag_service):
        """Test /learn command handles service failures gracefully."""
        content = "This is test content for learning."
        mock_message.text = f"/learn {content}"
        mock_message.from_user.id = 123456789  # Admin ID

        with (
            patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}),
            patch(
                "src.api.handlers.rag_handlers.get_rag_service",
                return_value=mock_rag_service,
            ),
        ):
            mock_rag_service.add_document.return_value = False

            await cmd_learn(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "Learning Failed" in response_text


class TestRAGAnalyticsCommand(TestRAGHandlers):
    """Test cases for /rag_analytics command."""

    @pytest.mark.asyncio
    async def test_rag_analytics_non_admin(self, mock_message):
        """Test /rag_analytics command rejects non-admin users."""
        mock_message.text = "/rag_analytics"
        mock_message.from_user.id = 999999999  # Non-admin ID

        with patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}):
            await cmd_rag_analytics(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            assert "Admin Only" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_rag_analytics_successful(self, mock_message, mock_rag_service):
        """Test /rag_analytics command shows system analytics."""
        mock_message.text = "/rag_analytics"
        mock_message.from_user.id = 123456789  # Admin ID

        health_status = {
            "status": "healthy",
            "chromadb_available": True,
            "collection_exists": True,
            "document_count": 150,
        }

        with (
            patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}),
            patch(
                "src.api.handlers.rag_handlers.get_rag_service",
                return_value=mock_rag_service,
            ),
        ):
            mock_rag_service.health_check.return_value = health_status

            await cmd_rag_analytics(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]

            assert "RAG System Analytics" in response_text
            assert "Service Health" in response_text
            assert "✅ healthy" in response_text
            assert "150" in response_text  # Document count
            assert "Admin Actions" in response_text


class TestPaginationHelpers(TestRAGHandlers):
    """Test cases for pagination helper functions."""

    def test_format_search_results_no_results(self):
        """Test format_search_results with no results."""
        result = format_search_results([], "test query")

        assert "No Results Found" in result
        assert "test query" in result

    def test_format_search_results_with_results(self, sample_search_results):
        """Test format_search_results with valid results."""
        result = format_search_results(
            sample_search_results, "Python", page=1, page_size=2
        )

        assert "Search Results" in result
        assert "Python" in result
        assert "showing page 1/2" in result
        assert "Result 1" in result
        assert "Result 2" in result
        assert "high-level programming language" in result

    def test_create_pagination_keyboard_single_page(self):
        """Test pagination keyboard for single page."""
        keyboard = create_pagination_keyboard("test query", 1, 1, 123456789)

        # Should only have action buttons, no navigation
        assert len(keyboard.inline_keyboard) == 1
        assert keyboard.inline_keyboard[0][0].text == "🔄 New Search"
        assert keyboard.inline_keyboard[0][1].text == "❌ Close"

    def test_create_pagination_keyboard_multiple_pages(self):
        """Test pagination keyboard for multiple pages."""
        keyboard = create_pagination_keyboard("test query", 2, 5, 123456789)

        # Should have navigation and action buttons
        assert len(keyboard.inline_keyboard) == 2

        # Navigation row
        nav_row = keyboard.inline_keyboard[0]
        assert len(nav_row) == 3
        assert nav_row[0].text == "⬅️ Previous"
        assert nav_row[1].text == "2/5"
        assert nav_row[2].text == "Next ➡️"

    @pytest.mark.asyncio
    async def test_search_pagination_next_page(
        self, mock_callback_query, sample_search_results
    ):
        """Test pagination callback for next page."""
        # Setup search state
        user_id = mock_callback_query.from_user.id
        _search_pagination[user_id] = {
            "query": "Python",
            "results": sample_search_results,
            "current_page": 1,
            "page_size": 2,
        }

        mock_callback_query.data = "rag_search_next_123456789"

        with patch(
            "src.api.handlers.rag_handlers.format_search_results"
        ) as mock_format:
            mock_format.return_value = "Formatted results page 2"

            await handle_search_pagination(mock_callback_query)

            # Check state updated
            assert _search_pagination[user_id]["current_page"] == 2

            # Check message updated
            mock_callback_query.message.edit_text.assert_called_once()
            mock_callback_query.answer.assert_called_once()

    @pytest.mark.asyncio
    async def test_search_pagination_expired_session(self, mock_callback_query):
        """Test pagination callback with expired session."""
        mock_callback_query.data = "rag_search_next_123456789"

        await handle_search_pagination(mock_callback_query)

        mock_callback_query.answer.assert_called_once_with(
            "❌ Search session expired. Please start a new search.", show_alert=True
        )

    @pytest.mark.asyncio
    async def test_search_pagination_close(
        self, mock_callback_query, sample_search_results
    ):
        """Test pagination callback to close search."""
        user_id = mock_callback_query.from_user.id
        _search_pagination[user_id] = {
            "query": "Python",
            "results": sample_search_results,
            "current_page": 1,
            "page_size": 2,
        }

        mock_callback_query.data = "rag_search_close_123456789"

        await handle_search_pagination(mock_callback_query)

        # Check state cleaned up
        assert user_id not in _search_pagination

        # Check message deleted
        mock_callback_query.message.delete.assert_called_once()
        mock_callback_query.answer.assert_called_once()


class TestRAGServiceIntegration(TestRAGHandlers):
    """Test RAG service integration."""

    @pytest.mark.asyncio
    async def test_get_rag_service_singleton(self, mock_rag_service):
        """Test that get_rag_service returns singleton instance."""
        with (
            patch("src.api.handlers.rag_handlers._rag_service", None),
            patch(
                "src.api.handlers.rag_handlers.RAGService",
                return_value=mock_rag_service,
            ),
        ):
            service1 = await get_rag_service()
            service2 = await get_rag_service()

            assert service1 is service2
            mock_rag_service.initialize.assert_called_once()


class TestEdgeCases(TestRAGHandlers):
    """Test edge cases and error conditions."""

    @pytest.mark.asyncio
    async def test_search_with_very_long_query(self, mock_message, mock_rag_service):
        """Test search command with very long query."""
        long_query = "search " + "very long query " * 50
        mock_message.text = f"/search {long_query}"

        with patch(
            "src.api.handlers.rag_handlers.get_rag_service",
            return_value=mock_rag_service,
        ):
            mock_rag_service.search.return_value = []

            await cmd_search(mock_message)

            mock_message.reply.assert_called_once()
            # Should handle long queries gracefully

    @pytest.mark.asyncio
    async def test_learn_with_unicode_content(self, mock_message, mock_rag_service):
        """Test learn command with unicode content."""
        unicode_content = "Python supports unicode: 🐍 中文 العربية 日本語"
        mock_message.text = f"/learn {unicode_content}"
        mock_message.from_user.id = 123456789  # Admin ID

        with (
            patch("src.api.handlers.rag_handlers.ADMIN_IDS", {123456789}),
            patch(
                "src.api.handlers.rag_handlers.get_rag_service",
                return_value=mock_rag_service,
            ),
        ):
            mock_rag_service.add_document.return_value = True

            await cmd_learn(mock_message)

            mock_message.reply.assert_called_once()
            call_args = mock_message.reply.call_args
            response_text = call_args[0][0]
            assert "Successfully Learned" in response_text

    def test_format_search_results_content_truncation(self, sample_search_results):
        """Test that long content is properly truncated."""
        long_content = "This is a very long content " * 50
        sample_search_results[0]["content"] = long_content

        result = format_search_results(sample_search_results, "test")

        assert "..." in result  # Should indicate truncation
        assert len(result.split("\n")[2]) < 300  # Content line should be truncated
