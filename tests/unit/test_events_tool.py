"""Tests for the Events tool."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.tools.events_tool import EventsTool


class TestEventsTool:
    """Test suite for EventsTool."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        session = AsyncMock()
        session.add = MagicMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.refresh = AsyncMock()
        return session

    @pytest.fixture
    def events_tool(self, mock_session):
        """Create an EventsTool instance for testing."""
        return EventsTool(mock_session, user_id=12345)

    @pytest.mark.asyncio
    async def test_create_event(self, events_tool, mock_session):
        """Test creating a new event."""
        # Mock the database operations
        mock_event = MagicMock()
        mock_event.event_id = "test_event_123"
        mock_event.created_at = datetime.now(timezone.utc)

        # Mock the query and commit
        mock_session.commit = AsyncMock()

        # Test event creation
        result = await events_tool.create_event(
            event="test_event", payload={"key": "value"}
        )

        assert result["success"] is True
        assert result["event_type"] == "test_event"
        assert result["payload"] == {"key": "value"}
        assert result["status"] == "unread"

    @pytest.mark.asyncio
    async def test_create_event_minimal(self, events_tool):
        """Test creating an event with minimal parameters."""
        result = await events_tool.create_event(event="minimal_event")

        assert result["success"] is True
        assert result["event_type"] == "minimal_event"
        assert result["payload"] == {}
        assert result["status"] == "unread"

    @pytest.mark.asyncio
    async def test_create_event_empty_event_type(self, events_tool):
        """Test creating an event with empty event type."""
        result = await events_tool.create_event(event="")

        assert result["success"] is False
        assert "Failed to create event" in result["message"]

    @pytest.mark.asyncio
    async def test_get_events_all(self, events_tool, mock_session):
        """Test getting all events for a user."""
        # Mock database query results
        mock_event1 = MagicMock()
        mock_event1.event_id = "event1"
        mock_event1.event_type = "type1"
        mock_event1.data = {"data": "value1"}
        mock_event1.status = "unread"
        mock_event1.created_at = datetime.now(timezone.utc)
        mock_event1.updated_at = None

        mock_event2 = MagicMock()
        mock_event2.event_id = "event2"
        mock_event2.event_type = "type2"
        mock_event2.data = {"data": "value2"}
        mock_event2.status = "read"
        mock_event2.created_at = datetime.now(timezone.utc)
        mock_event2.updated_at = datetime.now(timezone.utc)

        # Mock SQLAlchemy query
        mock_query = AsyncMock()
        mock_query.where = MagicMock(return_value=mock_query)
        mock_query.order_by = MagicMock(return_value=mock_query)
        mock_query.limit = MagicMock(return_value=mock_query)
        mock_query.offset = MagicMock(return_value=mock_query)
        mock_scalars = AsyncMock()
        mock_scalars.all = MagicMock(return_value=[mock_event1, mock_event2])
        mock_query.scalars = MagicMock(return_value=mock_scalars)

        # Mock count query
        mock_count_query = AsyncMock()
        mock_count_query.where = MagicMock(return_value=mock_count_query)
        mock_count_scalars = AsyncMock()
        mock_count_scalars.all = MagicMock(return_value=[mock_event1, mock_event2])
        mock_count_query.scalars = MagicMock(return_value=mock_count_scalars)

        # Mock select function
        mock_select = MagicMock()
        mock_select.return_value = mock_query
        mock_count_select = MagicMock()
        mock_count_select.return_value = mock_count_query

        # Patch the select function
        import src.core.tools.events_tool

        original_select = src.core.tools.events_tool.select
        try:
            src.core.tools.events_tool.select = mock_select

            result = await events_tool.get_events()

            assert result["success"] is True
            assert result["count"] == 2
            assert len(result["events"]) == 2

            # Check event data structure
            event1 = result["events"][0]
            assert event1["event_id"] == "event1"
            assert event1["event_type"] == "type1"
            assert event1["payload"] == {"data": "value1"}
            assert event1["priority"] == "normal"
            assert event1["status"] == "unread"

        finally:
            # Restore original function
            src.core.tools.events_tool.select = original_select

    @pytest.mark.asyncio
    async def test_get_events_with_filters(self, events_tool):
        """Test getting events with filters applied."""
        # Test with filters
        result = await events_tool.get_events(
            event_filter="test_filter",
            read_status=True,
            priority="high",
            tags=["important"],
            limit=10,
            offset=5,
            sort_by="created_at",
            sort_order="asc",
        )

        # The test will pass with a mock that returns empty results
        assert result["success"] is True
        assert result["filters"]["event_filter"] == "test_filter"
        assert result["filters"]["read_status"] is True
        assert result["filters"]["priority"] == "high"
        assert result["filters"]["tags"] == ["important"]
        assert result["limit"] == 10
        assert result["offset"] == 5
        assert result["sort"]["sort_by"] == "created_at"
        assert result["sort"]["sort_order"] == "asc"

    @pytest.mark.asyncio
    async def test_mark_events_read(self, events_tool, mock_session):
        """Test marking events as read."""
        # Mock query result
        mock_event = MagicMock()
        mock_event.event_id = "test_event"
        mock_event.status = "unread"
        mock_event.updated_at = None

        mock_query = AsyncMock()
        mock_query.where = MagicMock(return_value=mock_query)
        mock_scalars = AsyncMock()
        mock_scalars.all = MagicMock(return_value=[mock_event])
        mock_query.scalars = MagicMock(return_value=mock_scalars)

        # Mock select function
        mock_select = MagicMock()
        mock_select.return_value = mock_query

        import src.core.tools.events_tool

        original_select = src.core.tools.events_tool.select
        try:
            src.core.tools.events_tool.select = mock_select

            result = await events_tool.mark_as_read("test_event")

            assert result["success"] is True
            assert result["updated_count"] == 1
            assert result["found_count"] == 1
            assert "test_event" in result["event_ids"]

        finally:
            src.core.tools.events_tool.select = original_select

    @pytest.mark.asyncio
    async def test_mark_events_read_multiple(self, events_tool):
        """Test marking multiple events as read."""
        event_ids = ["event1", "event2", "event3"]

        result = await events_tool.mark_as_read(event_ids)

        # With empty mock results, should return not found
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_mark_events_unread(self, events_tool):
        """Test marking events as unread."""
        result = await events_tool.mark_as_unread("test_event")

        # With empty mock results, should return not found
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_delete_events(self, events_tool):
        """Test deleting events."""
        result = await events_tool.delete_events("test_event")

        # With empty mock results, should return not found
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_delete_events_multiple(self, events_tool):
        """Test deleting multiple events."""
        event_ids = ["event1", "event2"]

        result = await events_tool.delete_events(event_ids)

        # With empty mock results, should return not found
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_get_event_stats(self, events_tool):
        """Test getting event statistics."""
        # Mock query result
        mock_event1 = MagicMock()
        mock_event1.event_type = "type1"
        mock_event1.status = "unread"
        mock_event1.priority = "normal"
        mock_event1.created_at = datetime.now(timezone.utc)

        mock_event2 = MagicMock()
        mock_event2.event_type = "type2"
        mock_event2.status = "read"
        mock_event2.priority = "high"
        mock_event2.created_at = datetime.now(timezone.utc)

        mock_query = AsyncMock()
        mock_query.where = MagicMock(return_value=mock_query)
        mock_scalars = AsyncMock()
        mock_scalars.all = MagicMock(return_value=[mock_event1, mock_event2])
        mock_query.scalars = MagicMock(return_value=mock_scalars)

        mock_select = MagicMock()
        mock_select.return_value = mock_query

        import src.core.tools.events_tool

        original_select = src.core.tools.events_tool.select
        try:
            src.core.tools.events_tool.select = mock_select

            result = await events_tool.get_event_stats()

            assert result["success"] is True
            assert result["user_id"] == 12345
            assert result["total_events"] == 2
            assert result["unread_events"] == 1
            assert result["read_events"] == 1

            # Check priority counts
            assert result["priority_counts"]["normal"] == 1
            assert result["priority_counts"]["high"] == 1

            # Check event types
            assert "type1" in result["event_types"]
            assert "type2" in result["event_types"]

        finally:
            src.core.tools.events_tool.select = original_select

    @pytest.mark.asyncio
    async def test_get_event_stats_empty(self, events_tool):
        """Test getting event statistics with no events."""
        result = await events_tool.get_event_stats()

        # With empty mock results, should return success with zero counts
        assert result["success"] is True
        assert result["total_events"] == 0
        assert result["unread_events"] == 0
        assert result["read_events"] == 0

    @pytest.mark.asyncio
    async def test_error_handling_create_event(self, events_tool, mock_session):
        """Test error handling when creating event fails."""
        mock_session.commit.side_effect = Exception("Database error")

        result = await events_tool.create_event(event="test_event")

        assert result["success"] is False
        assert "Database error" in result["error"]
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_error_handling_get_events(self, events_tool, mock_session):
        """Test error handling when getting events fails."""
        # Mock select to raise an exception
        import src.core.tools.events_tool

        original_select = src.core.tools.events_tool.select

        def mock_select_error(*args, **kwargs):
            raise Exception("Query error")

        try:
            src.core.tools.events_tool.select = mock_select_error

            result = await events_tool.get_events()

            assert result["success"] is False
            assert "Failed to retrieve events" in result["message"]

        finally:
            src.core.tools.events_tool.select = original_select

    @pytest.mark.asyncio
    async def test_validate_event_types(self, events_tool):
        """Test validation of event types."""
        # Test valid string
        result = await events_tool.create_event(event="valid_event")
        assert result["success"] is True

        # Test None event
        result = await events_tool.create_event(event=None)
        assert result["success"] is False
        assert "Invalid event field" in result["error"]

        # Test empty string
        result = await events_tool.create_event(event="")
        assert result["success"] is False
        assert "Invalid event field" in result["error"]

    @pytest.mark.asyncio
    async def test_validate_tags_input(self, events_tool):
        """Test validation of tags input."""
        # Test valid list
        result = await events_tool.create_event(event="test", tags=["tag1", "tag2"])
        assert result["success"] is True
        assert result["tags"] == ["tag1", "tag2"]

        # Test None tags (should default to empty list)
        result = await events_tool.create_event(event="test", tags=None)
        assert result["success"] is True
        assert result["tags"] == []

        # Test empty list
        result = await events_tool.create_event(event="test", tags=[])
        assert result["success"] is True
        assert result["tags"] == []
