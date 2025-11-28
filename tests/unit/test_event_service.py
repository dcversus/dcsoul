"""Unit tests for EventService and ApiKeyService."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.api_key import ApiKey
from src.core.models.event import Event
from src.core.services.event_service import ApiKeyService, EventService


class TestEventService:
    """Test cases for EventService."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock async session."""
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.refresh = AsyncMock()
        session.add = MagicMock()
        return session

    @pytest.fixture
    def event_service(self, mock_session):
        """Create EventService instance with mock session."""
        return EventService(mock_session)

    @pytest.fixture
    def sample_event_data(self):
        """Sample event data for testing."""
        return {
            "event_id": "test_event_123",
            "user_id": 12345,
            "event_type": "button_click",
            "data": {"button_id": "test_btn", "action": "click"},
            "chat_id": 67890,
            "event_subtype": "main_menu",
            "button_text": "Test Button",
            "callback_data": "test_action",
        }

    @pytest.mark.asyncio
    async def test_create_event_success(
        self, event_service, mock_session, sample_event_data
    ):
        """Test successful event creation."""
        # Mock the get_event_by_id call to return None (no duplicate)
        event_service.get_event_by_id = AsyncMock(return_value=None)

        # Mock the database operations
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        # Create the event
        event = await event_service.create_event(**sample_event_data)

        # Verify session operations
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

        # Verify the event was created with correct data
        assert event.event_id == sample_event_data["event_id"]
        assert event.user_id == sample_event_data["user_id"]
        assert event.event_type == sample_event_data["event_type"]
        assert event.chat_id == sample_event_data["chat_id"]
        assert event.status == "unread"  # Default status

    @pytest.mark.asyncio
    async def test_create_event_duplicate_error(self, event_service, sample_event_data):
        """Test error when creating duplicate event."""
        # Mock existing event
        existing_event = Event(event_id=sample_event_data["event_id"])
        event_service.get_event_by_id = AsyncMock(return_value=existing_event)

        # Should raise ValueError for duplicate
        with pytest.raises(ValueError, match=r"Event with ID .* already exists"):
            await event_service.create_event(**sample_event_data)

    @pytest.mark.asyncio
    async def test_get_event_by_id_found(self, event_service, mock_session):
        """Test getting event by ID when found."""
        event_id = "test_event_123"
        expected_event = Event(event_id=event_id, user_id=12345)

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected_event
        mock_session.execute.return_value = mock_result

        event = await event_service.get_event_by_id(event_id)

        assert event == expected_event
        mock_session.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_event_by_id_not_found(self, event_service, mock_session):
        """Test getting event by ID when not found."""
        event_id = "nonexistent_event"

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        event = await event_service.get_event_by_id(event_id)

        assert event is None

    @pytest.mark.asyncio
    async def test_get_events_for_user(self, event_service, mock_session):
        """Test getting events for a specific user."""
        user_id = 12345
        status = "unread"
        event_type = "button_click"
        limit = 50
        offset = 0

        # Mock events
        events = [
            Event(
                event_id="event1", user_id=user_id, status=status, event_type=event_type
            ),
            Event(
                event_id="event2", user_id=user_id, status=status, event_type=event_type
            ),
        ]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = events
        mock_session.execute.return_value = mock_result

        result = await event_service.get_events_for_user(
            user_id=user_id,
            status=status,
            event_type=event_type,
            limit=limit,
            offset=offset,
        )

        assert len(result) == 2
        assert all(event.user_id == user_id for event in result)
        assert all(event.status == status for event in result)
        assert all(event.event_type == event_type for event in result)

    @pytest.mark.asyncio
    async def test_get_unread_events(self, event_service, mock_session):
        """Test getting unread events."""
        event_types = ["button_click", "message"]
        limit = 100

        events = [
            Event(event_id="event1", status="unread", event_type="button_click"),
            Event(event_id="event2", status="unread", event_type="message"),
        ]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = events
        mock_session.execute.return_value = mock_result

        result = await event_service.get_unread_events(
            limit=limit, event_types=event_types
        )

        assert len(result) == 2
        assert all(event.status == "unread" for event in result)

    @pytest.mark.asyncio
    async def test_update_event_status_success(self, event_service, mock_session):
        """Test successful event status update."""
        event_id = "test_event_123"
        status = "completed"

        # Mock the existing event
        existing_event = Event(event_id=event_id, processing_attempts=2)
        event_service.get_event_by_id = AsyncMock(return_value=existing_event)

        # Mock successful update
        mock_result = MagicMock()
        mock_result.rowcount = 1
        mock_session.execute.return_value = mock_result

        result = await event_service.update_event_status(event_id, status)

        assert result is True
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_event_status_with_error(self, event_service, mock_session):
        """Test event status update with error message."""
        event_id = "test_event_123"
        status = "failed"
        error_message = "Processing failed"

        # Mock the existing event
        existing_event = Event(event_id=event_id, processing_attempts=1)
        event_service.get_event_by_id = AsyncMock(return_value=existing_event)

        # Mock successful update
        mock_result = MagicMock()
        mock_result.rowcount = 1
        mock_session.execute.return_value = mock_result

        result = await event_service.update_event_status(
            event_id, status, error_message
        )

        assert result is True

    @pytest.mark.asyncio
    async def test_update_event_status_database_error(
        self, event_service, mock_session
    ):
        """Test event status update with database error."""
        event_id = "test_event_123"
        status = "completed"

        # Mock database error
        mock_session.execute.side_effect = Exception("Database error")

        result = await event_service.update_event_status(event_id, status)

        assert result is False
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_mark_events_as_read(self, event_service, mock_session):
        """Test marking multiple events as read."""
        event_ids = ["event1", "event2", "event3"]

        # Mock successful update
        mock_result = MagicMock()
        mock_result.rowcount = 3
        mock_session.execute.return_value = mock_result

        result = await event_service.mark_events_as_read(event_ids)

        assert result == 3
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_old_events(self, event_service, mock_session):
        """Test deleting old events."""
        days = 30

        # Mock successful deletion
        mock_result = MagicMock()
        mock_result.rowcount = 10
        mock_session.execute.return_value = mock_result

        result = await event_service.delete_old_events(days)

        assert result == 10
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_event_statistics(self, event_service, mock_session):
        """Test getting event statistics."""
        # Mock events with various statuses and types
        events = [
            Event(
                event_id="event1",
                status="unread",
                event_type="button_click",
                created_at=datetime.now(timezone.utc) - timedelta(days=1),
            ),
            Event(
                event_id="event2",
                status="read",
                event_type="message",
                created_at=datetime.now(timezone.utc) - timedelta(days=2),
            ),
            Event(
                event_id="event3",
                status="completed",
                event_type="button_click",
                created_at=datetime.now(timezone.utc) - timedelta(days=1),
            ),
        ]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = events
        mock_session.execute.return_value = mock_result

        stats = await event_service.get_event_statistics(days=7)

        assert stats["total_events"] == 3
        assert stats["unread_events"] == 1
        assert stats["read_events"] == 1
        assert stats["completed_events"] == 1
        assert "button_click" in stats["event_types"]
        assert "message" in stats["event_types"]
        assert stats["event_types"]["button_click"] == 2
        assert stats["event_types"]["message"] == 1

    @pytest.mark.asyncio
    async def test_search_events(self, event_service, mock_session):
        """Test searching events by content."""
        query = "test"
        user_id = 12345
        event_type = "button_click"
        status = "unread"

        events = [
            Event(
                event_id="event1",
                user_id=user_id,
                event_type=event_type,
                status=status,
                button_text="Test Button",
            ),
        ]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = events
        mock_session.execute.return_value = mock_result

        result = await event_service.search_events(
            query=query, user_id=user_id, event_type=event_type, status=status
        )

        assert len(result) == 1
        assert result[0].user_id == user_id
        assert result[0].event_type == event_type
        assert result[0].status == status

    @pytest.mark.asyncio
    async def test_get_events_by_type_and_status(self, event_service, mock_session):
        """Test getting events filtered by type and status."""
        event_type = "button_click"
        status = "unread"
        limit = 100

        events = [
            Event(event_id="event1", event_type=event_type, status=status),
            Event(event_id="event2", event_type=event_type, status=status),
        ]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = events
        mock_session.execute.return_value = mock_result

        result = await event_service.get_events_by_type_and_status(
            event_type, status, limit
        )

        assert len(result) == 2
        assert all(event.event_type == event_type for event in result)
        assert all(event.status == status for event in result)


class TestApiKeyService:
    """Test cases for ApiKeyService."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock async session."""
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock()
        session.commit = AsyncMock()
        session.rollback = AsyncMock()
        session.refresh = AsyncMock()
        session.add = MagicMock()
        return session

    @pytest.fixture
    def api_key_service(self, mock_session):
        """Create ApiKeyService instance with mock session."""
        return ApiKeyService(mock_session)

    @pytest.mark.asyncio
    async def test_create_api_key_success(self, api_key_service, mock_session):
        """Test successful API key creation."""
        name = "Test API Key"
        created_by = 12345
        allowed_event_types = ["button_click", "message"]
        rate_limit_per_minute = 60
        rate_limit_per_hour = 1000
        description = "Test key"

        # Mock the result
        mock_session.execute.return_value = MagicMock()

        api_key, raw_key = await api_key_service.create_api_key(
            name=name,
            created_by=created_by,
            allowed_event_types=allowed_event_types,
            rate_limit_per_minute=rate_limit_per_minute,
            rate_limit_per_hour=rate_limit_per_hour,
            description=description,
        )

        # Verify session operations
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

        # Verify the API key was created
        assert api_key.name == name
        assert api_key.created_by == created_by
        assert api_key.rate_limit_per_minute == rate_limit_per_minute
        assert api_key.rate_limit_per_hour == rate_limit_per_hour
        assert api_key.description == description
        assert raw_key is not None
        assert len(raw_key) > 0

    @pytest.mark.asyncio
    async def test_get_api_keys_by_creator(self, api_key_service, mock_session):
        """Test getting API keys by creator."""
        created_by = 12345

        # Mock API keys
        api_keys = [
            ApiKey(name="Key 1", created_by=created_by),
            ApiKey(name="Key 2", created_by=created_by),
        ]

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = api_keys
        mock_session.execute.return_value = mock_result

        result = await api_key_service.get_api_keys_by_creator(created_by)

        assert len(result) == 2
        assert all(key.created_by == created_by for key in result)

    @pytest.mark.asyncio
    async def test_deactivate_api_key_success(self, api_key_service, mock_session):
        """Test successful API key deactivation."""
        api_key_id = 1

        # Mock successful update
        mock_result = MagicMock()
        mock_result.rowcount = 1
        mock_session.execute.return_value = mock_result

        result = await api_key_service.deactivate_api_key(api_key_id)

        assert result is True
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_api_key_by_id_found(self, api_key_service, mock_session):
        """Test getting API key by ID when found."""
        api_key_id = 1
        expected_key = ApiKey(id=api_key_id, name="Test Key")

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = expected_key
        mock_session.execute.return_value = mock_result

        api_key = await api_key_service.get_api_key_by_id(api_key_id)

        assert api_key == expected_key

    @pytest.mark.asyncio
    async def test_get_api_key_by_id_not_found(self, api_key_service, mock_session):
        """Test getting API key by ID when not found."""
        api_key_id = 999

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        api_key = await api_key_service.get_api_key_by_id(api_key_id)

        assert api_key is None
