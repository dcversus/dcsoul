"""Tests for the Reminder tool and service."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.services.reminder_service import ReminderService
from src.core.tools.reminder_tool import ReminderTool


class TestReminderTool:
    """Test suite for ReminderTool."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        return AsyncMock()

    @pytest.fixture
    def mock_tool_executor(self):
        """Create a mock tool executor."""
        return AsyncMock()

    @pytest.fixture
    def reminder_tool(self, mock_session, mock_tool_executor):
        """Create a ReminderTool instance for testing."""
        with patch("src.core.services.reminder_service.LLMService"):
            return ReminderTool(
                mock_session, user_id=12345, tool_executor=mock_tool_executor
            )

    @pytest.mark.asyncio
    async def test_create_reminder_with_datetime(self, reminder_tool):
        """Test creating a reminder with datetime object."""
        reminder_time = datetime.now(timezone.utc) + timedelta(hours=2)
        prompt = "Test reminder prompt"
        destination = "chat:12345"

        with patch.object(
            reminder_tool.reminder_service, "create_reminder"
        ) as mock_create:
            mock_create.return_value = {
                "success": True,
                "reminder_id": "rem_12345_abcde",
                "prompt": prompt,
                "destination": destination,
                "hours_until": 2.0,
                "status": "active",
            }

            result = await reminder_tool.create_reminder(
                prompt=prompt, reminder_time=reminder_time, destination=destination
            )

            assert result["success"] is True
            assert result["prompt"] == prompt
            assert result["destination"] == destination
            assert result["status"] == "active"
            assert result["hours_until"] == 2.0
            mock_create.assert_called_once_with(
                user_id=12345,
                prompt=prompt,
                reminder_time=reminder_time,
                destination=destination,
                title=None,
                description=None,
                tags=None,
            )

    @pytest.mark.asyncio
    async def test_delete_reminder(self, reminder_tool):
        """Test deleting a reminder."""
        with patch.object(
            reminder_tool.reminder_service, "delete_reminder"
        ) as mock_delete:
            mock_delete.return_value = {
                "success": True,
                "reminder_id": "rem1",
                "message": "Reminder 'rem1' cancelled successfully",
            }

            result = await reminder_tool.delete_reminder("rem1")

            assert result["success"] is True
            assert result["reminder_id"] == "rem1"
            mock_delete.assert_called_once_with(user_id=12345, reminder_id="rem1")


class TestReminderService:
    """Test suite for ReminderService."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock database session."""
        return AsyncMock()

    @pytest.fixture
    def mock_tool_executor(self):
        """Create a mock tool executor."""
        return AsyncMock()

    @pytest.fixture
    def reminder_service(self, mock_session, mock_tool_executor):
        """Create a ReminderService instance for testing."""
        with patch("src.core.services.reminder_service.LLMService"):
            return ReminderService(mock_session, mock_tool_executor)

    @pytest.mark.asyncio
    async def test_create_reminder_validation(self, reminder_service):
        """Test reminder creation validation."""
        # Test empty prompt
        result = await reminder_service.create_reminder(
            user_id=12345, prompt="", reminder_time="in 1 hour", destination="chat:123"
        )
        assert result["success"] is False
        assert "prompt is required" in result["error"]

    @pytest.mark.asyncio
    async def test_parse_natural_time(self, reminder_service):
        """Test parsing natural language time expressions."""
        now = datetime.now(timezone.utc)

        # Test various natural time expressions
        test_cases = [
            ("in 15 minutes", 15.0 / 60),
            ("in 1 hour", 1.0),
            ("tomorrow", 24.0),
        ]

        for expression, expected_hours in test_cases:
            result = await reminder_service._parse_natural_time(expression)
            hours_diff = (result - now).total_seconds() / 3600
            assert hours_diff == pytest.approx(expected_hours, rel=1e-2)

    @pytest.mark.asyncio
    async def test_generate_cron_expression(self, reminder_service):
        """Test generating cron expressions."""
        dt = datetime(2023, 12, 25, 14, 30, 0, tzinfo=timezone.utc)
        cron_expr = reminder_service._generate_cron_expression(dt)
        assert cron_expr == "30 14 25 12 *"

    @pytest.mark.asyncio
    async def test_send_reminder_message(self, reminder_service):
        """Test sending reminder message to destination."""
        reminder = MagicMock()
        reminder.destination = "chat:123456"
        message = "Test reminder message"

        result = await reminder_service._send_reminder_message(reminder, message)
        assert result["success"] is True
        assert result["destination"] == "chat:123456"
        assert result["message_length"] == len(message)
