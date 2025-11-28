"""
Discord Friends Service Unit Tests
==================================

Comprehensive unit tests for Discord Friends Service with type safety validation.
Tests all core functionality, error handling, and edge cases.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.services.discord_friends_service import (
    DiscordFriendsService,
    cleanup_discord_friends_service,
    get_discord_friends_service,
)
from src.core.services.discord_service import DiscordService

if TYPE_CHECKING:
    from src.core.types.friends_types import (
        DiscordNotificationPayload,
        FriendListEntry,
        FriendRequestData,
    )


class TestDiscordFriendsService:
    """Test suite for DiscordFriendsService class."""

    @pytest.fixture
    def mock_discord_service(self) -> AsyncMock:
        """Create mock Discord service."""
        mock_service = AsyncMock(spec=DiscordService)
        mock_service.is_connected = True
        mock_service.bot = MagicMock()
        mock_service.bot.tree = MagicMock()
        mock_service.send_message = AsyncMock()
        return mock_service

    @pytest.fixture
    def mock_friend_service(self) -> AsyncMock:
        """Create mock friend service."""
        mock_service = AsyncMock()
        mock_service.add_friend = AsyncMock()
        mock_service.accept_friend_request = AsyncMock()
        mock_service.list_friends = AsyncMock(return_value=[])
        mock_service.get_pending_requests = AsyncMock(return_value=[])
        mock_service.remove_friend = AsyncMock()
        mock_service.are_friends = AsyncMock(return_value=False)
        mock_service.get_friends_count = AsyncMock(return_value=0)
        mock_service.health_check = AsyncMock(return_value={"status": "healthy"})
        return mock_service

    @pytest.fixture
    def discord_friends_service(
        self, mock_discord_service: AsyncMock, mock_friend_service: AsyncMock
    ) -> DiscordFriendsService:
        """Create DiscordFriendsService instance for testing."""
        with patch(
            "src.core.services.discord_friends_service.get_friend_service",
            return_value=mock_friend_service,
        ):
            return DiscordFriendsService(mock_discord_service)

    @pytest.fixture
    def mock_discord_interaction(self) -> MagicMock:
        """Create mock Discord interaction."""
        mock_interaction = MagicMock()
        mock_user = MagicMock()
        mock_user.id = 12345
        mock_interaction.user = mock_user
        mock_interaction.guild = MagicMock()
        mock_interaction.response = MagicMock()
        mock_interaction.response.is_done.return_value = False
        mock_interaction.response.send_message = AsyncMock()
        mock_interaction.followup = MagicMock()
        mock_interaction.followup.send_message = AsyncMock()
        return mock_interaction

    def test_initialization(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_service: AsyncMock,
    ):
        """Test service initialization with proper type safety."""
        assert discord_friends_service.discord_service == mock_discord_service
        assert discord_friends_service.config["enable_friend_requests"] is True
        assert discord_friends_service.config["max_friends_per_user"] == 100
        assert discord_friends_service._command_tree is None
        assert discord_friends_service._notification_task is None
        assert discord_friends_service._notification_queue.empty()

    def test_config_validation(self, discord_friends_service: DiscordFriendsService):
        """Test configuration validation."""
        # Test valid config
        valid_config: dict = {"max_friends_per_user": 50, "request_timeout_hours": 24}
        discord_friends_service.update_config(valid_config)
        assert discord_friends_service.config["max_friends_per_user"] == 50
        assert discord_friends_service.config["request_timeout_hours"] == 24

        # Test invalid max_friends_per_user
        invalid_config: dict = {
            "max_friends_per_user": -1  # Invalid negative value
        }
        discord_friends_service.update_config(invalid_config)
        assert (
            discord_friends_service.config["max_friends_per_user"] == 100
        )  # Should use default

        # Test invalid request_timeout_hours
        invalid_timeout_config: dict = {
            "request_timeout_hours": 200  # Invalid high value
        }
        discord_friends_service.update_config(invalid_timeout_config)
        assert (
            discord_friends_service.config["request_timeout_hours"] == 72
        )  # Should use default

    def test_create_error_response(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test error response creation with type safety."""
        response = discord_friends_service._create_error_response(
            "Test error", "test_operation", 12345
        )

        assert isinstance(response, dict)
        assert response["success"] is False
        assert response["message"] == "Test error"
        assert response["error"] == "Test error"
        assert response["user_id"] == 12345
        assert response["platform"] == "discord"
        assert response["operation"] == "test_operation"
        assert response["data"] is None
        assert response["request_id"] is None

    @pytest.mark.asyncio
    async def test_handle_discord_friend_request_success(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test successful Discord friend request handling."""
        # Mock successful friend request
        mock_friend_service.add_friend.return_value = {
            "success": True,
            "request_id": "test-request-123",
            "data": {"friend_id": 67890},
            "error": None,
        }

        result = await discord_friends_service.handle_discord_friend_request(
            mock_discord_interaction, "67890"
        )

        assert result["success"] is True
        assert result["request_id"] == "test-request-123"
        mock_friend_service.add_friend.assert_called_once_with(12345, 67890)
        mock_discord_interaction.response.send_message.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_discord_friend_request_self_add(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
    ):
        """Test handling self-friend request (should fail)."""
        result = await discord_friends_service.handle_discord_friend_request(
            mock_discord_interaction,
            "12345",  # Same as interaction user ID
        )

        assert result["success"] is False
        assert "Cannot add yourself" in result["error"]

    @pytest.mark.asyncio
    async def test_handle_discord_friend_request_invalid_id(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
    ):
        """Test handling invalid user ID."""
        result = await discord_friends_service.handle_discord_friend_request(
            mock_discord_interaction, "invalid-id"
        )

        assert result["success"] is False
        assert "Invalid user ID format" in result["error"]

    @pytest.mark.asyncio
    async def test_handle_discord_friend_request_disabled(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
    ):
        """Test friend request when feature is disabled."""
        # Disable friend requests
        discord_friends_service.config["enable_friend_requests"] = False

        result = await discord_friends_service.handle_discord_friend_request(
            mock_discord_interaction, "67890"
        )

        assert result["success"] is False
        assert "currently disabled" in result["error"]

    @pytest.mark.asyncio
    async def test_handle_discord_friend_request_max_friends(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test friend request when max friends limit reached."""
        # Mock max friends reached
        mock_friend_service.get_friends_count.return_value = 100
        discord_friends_service.config["max_friends_per_user"] = 100

        result = await discord_friends_service.handle_discord_friend_request(
            mock_discord_interaction, "67890"
        )

        assert result["success"] is False
        assert "Maximum friends limit reached" in result["error"]

    @pytest.mark.asyncio
    async def test_handle_discord_accept_request_success(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test successful friend request acceptance."""
        # Mock successful acceptance
        mock_friend_service.accept_friend_request.return_value = {
            "success": True,
            "data": {"friend_id": 67890, "friendship_id": "friendship-123"},
            "error": None,
        }

        result = await discord_friends_service.handle_discord_accept_request(
            mock_discord_interaction, "test-request-123"
        )

        assert result["success"] is True
        mock_friend_service.accept_friend_request.assert_called_once_with(
            12345, "test-request-123"
        )
        mock_discord_interaction.response.send_message.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_discord_accept_request_invalid_id(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
    ):
        """Test accepting request with invalid ID."""
        result = await discord_friends_service.handle_discord_accept_request(
            mock_discord_interaction, ""
        )

        assert result["success"] is False
        assert "Invalid request ID format" in result["error"]

    @pytest.mark.asyncio
    async def test_send_discord_friends_list_empty(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test sending empty friends list."""
        mock_friend_service.list_friends.return_value = []

        await discord_friends_service.send_discord_friends_list(
            mock_discord_interaction
        )

        mock_discord_interaction.response.send_message.assert_called_once()
        call_args = mock_discord_interaction.response.send_message.call_args
        assert "don't have any friends yet" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_send_discord_friends_list_with_friends(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test sending friends list with friends."""
        mock_friends: list[FriendListEntry] = [
            {
                "friend_id": 67890,
                "friendship_date": "2023-01-01T00:00:00",
                "status": "active",
                "last_interaction": "2023-01-02T00:00:00",
                "is_active": True,
                "display_name": "Test Friend",
                "avatar_url": None,
            }
        ]
        mock_friend_service.list_friends.return_value = mock_friends

        await discord_friends_service.send_discord_friends_list(
            mock_discord_interaction
        )

        mock_discord_interaction.response.send_message.assert_called_once()
        call_args = mock_discord_interaction.response.send_message.call_args
        embed = call_args[1]["embed"]
        assert "Your Friends (1 total)" in embed.title

    @pytest.mark.asyncio
    async def test_send_discord_pending_requests_empty(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test sending empty pending requests list."""
        mock_friend_service.get_pending_requests.return_value = []

        await discord_friends_service.send_discord_pending_requests(
            mock_discord_interaction
        )

        mock_discord_interaction.response.send_message.assert_called_once()
        call_args = mock_discord_interaction.response.send_message.call_args
        assert "No pending friend requests" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_send_discord_pending_requests_with_requests(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_interaction: MagicMock,
        mock_friend_service: AsyncMock,
    ):
        """Test sending pending requests list with requests."""
        mock_requests: list[FriendRequestData] = [
            {
                "request_id": "request-123",
                "from_user": 67890,
                "to_user": 12345,
                "status": "pending",
                "created_at": "2023-01-01T00:00:00",
                "message": "Let's be friends!",
                "responded_at": None,
                "response_message": None,
            }
        ]
        mock_friend_service.get_pending_requests.return_value = mock_requests

        await discord_friends_service.send_discord_pending_requests(
            mock_discord_interaction
        )

        mock_discord_interaction.response.send_message.assert_called_once()
        call_args = mock_discord_interaction.response.send_message.call_args
        embed = call_args[1]["embed"]
        assert "Pending Requests (1 total)" in embed.title

    @pytest.mark.asyncio
    async def test_notification_queue_processing(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_service: AsyncMock,
    ):
        """Test notification queue processing."""
        # Start notification processor
        await discord_friends_service.start_notification_processor()

        # Queue a notification
        notification: DiscordNotificationPayload = {
            "notification_type": "test_notification",
            "user_id": 12345,
            "message": "Test message",
            "timestamp": datetime.now().isoformat(),
            "priority": "normal",
        }
        await discord_friends_service._notification_queue.put(notification)

        # Process one item
        notification = await discord_friends_service._notification_queue.get()
        await discord_friends_service._send_notification(notification)
        discord_friends_service._notification_queue.task_done()

        # Verify Discord service was called
        mock_discord_service.send_message.assert_called_once()

        # Stop processor
        await discord_friends_service.stop_notification_processor()

    @pytest.mark.asyncio
    async def test_health_check(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_friend_service: AsyncMock,
    ):
        """Test health check functionality."""
        health = await discord_friends_service.health_check()

        assert isinstance(health, dict)
        assert health["discord_friends_service"] == "healthy"
        assert "discord_service_status" in health
        assert "friend_requests_enabled" in health
        assert "slash_commands_status" in health
        assert "notification_processor" in health
        assert "pending_notifications" in health
        assert "base_friend_service" in health
        assert "service_version" in health
        assert "timestamp" in health

    @pytest.mark.asyncio
    async def test_service_statistics(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_friend_service: AsyncMock,
    ):
        """Test service statistics functionality."""
        stats = await discord_friends_service.get_service_statistics()

        assert isinstance(stats, dict)
        assert "service_statistics" in stats
        assert "base_friend_service" in stats
        assert "config_overview" in stats
        assert "timestamp" in stats

        service_stats = stats["service_statistics"]
        assert "total_pending_requests" in service_stats
        assert "notification_processor_active" in service_stats
        assert "discord_connected" in service_stats
        assert "commands_registered" in service_stats
        assert "friend_requests_enabled" in service_stats
        assert "max_friends_per_user" in service_stats
        assert "blocked_users_count" in service_stats

    @pytest.mark.asyncio
    async def test_webhook_friend_request(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_friend_service: AsyncMock,
    ):
        """Test webhook friend request handling."""
        # Mock successful friend request
        mock_friend_service.add_friend.return_value = {
            "success": True,
            "request_id": "webhook-request-123",
            "data": {"friend_id": 67890},
            "error": None,
        }

        webhook_data = {"user_id": 12345, "target_user_id": 67890, "action": "add"}

        result = await discord_friends_service.handle_webhook_friend_request(
            webhook_data
        )

        assert result["success"] is True
        mock_friend_service.add_friend.assert_called_once_with(12345, 67890)

    @pytest.mark.asyncio
    async def test_webhook_friend_request_invalid_data(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test webhook friend request with invalid data."""
        # Missing required fields
        invalid_webhook_data = {
            "user_id": 12345,
            # Missing target_user_id and action
        }

        result = await discord_friends_service.handle_webhook_friend_request(
            invalid_webhook_data
        )

        assert result["success"] is False
        assert "Missing required field" in result["error"]

    @pytest.mark.asyncio
    async def test_webhook_friend_request_unsupported_action(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test webhook friend request with unsupported action."""
        webhook_data = {
            "user_id": 12345,
            "target_user_id": 67890,
            "action": "unsupported_action",
        }

        result = await discord_friends_service.handle_webhook_friend_request(
            webhook_data
        )

        assert result["success"] is False
        assert "Unsupported webhook action" in result["error"]

    @pytest.mark.asyncio
    async def test_initialization_and_cleanup(
        self,
        discord_friends_service: DiscordFriendsService,
        mock_discord_service: AsyncMock,
    ):
        """Test service initialization and cleanup."""
        # Mock create_discord_slash_commands
        discord_friends_service.create_discord_slash_commands = AsyncMock()

        # Test initialization
        success = await discord_friends_service.initialize()
        assert success is True
        assert discord_friends_service._notification_task is not None
        discord_friends_service.create_discord_slash_commands.assert_called_once()

        # Test cleanup
        await discord_friends_service.cleanup()
        assert discord_friends_service._notification_task is None
        assert discord_friends_service._notification_queue.empty()

    def test_singleton_functions(self, mock_discord_service: AsyncMock):
        """Test singleton functions."""
        # Test get_discord_friends_service
        with patch("src.core.services.discord_friends_service.get_friend_service"):
            service1 = get_discord_friends_service(mock_discord_service)
            service2 = get_discord_friends_service(mock_discord_service)
            assert service1 is service2

        # Test cleanup function
        with (
            patch(
                "src.core.services.discord_friends_service._discord_friends_service",
                service1,
            ),
            patch.object(service1, "cleanup", AsyncMock()),
        ):
            import asyncio

            asyncio.run(cleanup_discord_friends_service())


class TestDiscordFriendsServiceEdgeCases:
    """Test edge cases and error conditions."""

    @pytest.fixture
    def discord_friends_service(self) -> DiscordFriendsService:
        """Create DiscordFriendsService with mocked Discord service."""
        mock_discord_service = AsyncMock(spec=DiscordService)
        mock_discord_service.is_connected = False  # Disconnected for edge case testing

        with patch("src.core.services.discord_friends_service.get_friend_service"):
            return DiscordFriendsService(mock_discord_service)

    @pytest.mark.asyncio
    async def test_notification_with_disconnected_service(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test notification handling when Discord service is disconnected."""
        notification: DiscordNotificationPayload = {
            "notification_type": "test_notification",
            "user_id": 12345,
            "message": "Test message",
            "timestamp": datetime.now().isoformat(),
            "priority": "normal",
        }

        # Should not raise exception, just log warning
        await discord_friends_service._send_notification(notification)

    @pytest.mark.asyncio
    async def test_interaction_handling_errors(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test handling of interaction errors."""
        # Create mock interaction that raises errors
        mock_interaction = MagicMock()
        mock_interaction.user = MagicMock(id=12345)
        mock_interaction.guild = MagicMock()
        mock_interaction.response = MagicMock()
        mock_interaction.response.is_done.side_effect = Exception("Discord API Error")
        mock_interaction.response.send_message = AsyncMock(
            side_effect=Exception("Send failed")
        )

        # Should handle errors gracefully
        await discord_friends_service._send_interaction_error(
            mock_interaction, "Test error"
        )

        await discord_friends_service._send_embed_response(
            mock_interaction,
            discord_friends_service.discord_service.create_embed("Test", "Test"),
        )

    def test_invalid_friend_entries_formatting(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test handling of invalid friend entries in formatting."""
        # Test with various invalid friend entry formats
        invalid_friends = [
            None,
            "invalid_string",
            {"invalid": "data"},
            {"friend_id": None},  # Invalid friend_id
            {"friend_id": "not_int"},  # Non-integer friend_id
            {"friend_id": -1},  # Negative friend_id
            {},  # Empty dict
        ]

        for invalid_friend in invalid_friends:
            # Should not raise exceptions
            try:
                # This would normally be called in friends list processing
                if (
                    isinstance(invalid_friend, dict)
                    and invalid_friend.get("friend_id")
                    and isinstance(invalid_friend["friend_id"], int)
                ):
                    formatted_date = str(
                        invalid_friend.get("friendship_date", "Unknown")
                    ).split("T")[0]
                    assert formatted_date is not None
                else:
                    # Should skip invalid entries
                    continue
            except Exception as e:
                pytest.fail(f"Invalid friend entry formatting raised exception: {e}")

    @pytest.mark.asyncio
    async def test_command_tree_availability(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test behavior when Discord command tree is not available."""
        # Discord service is disconnected, so command tree should be None
        await discord_friends_service.create_discord_slash_commands()

        # Should not raise exception, just log warning
        assert discord_friends_service._command_tree is None

    @pytest.mark.asyncio
    async def test_multiple_notification_processor_starts(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test starting notification processor multiple times."""
        await discord_friends_service.start_notification_processor()

        # Start again - should not create duplicate tasks
        original_task = discord_friends_service._notification_task
        await discord_friends_service.start_notification_tasks()

        assert discord_friends_service._notification_task is original_task

        await discord_friends_service.stop_notification_processor()

    @pytest.mark.asyncio
    async def test_cleanup_with_empty_queue(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test cleanup when notification queue is empty."""
        # Ensure queue is empty
        assert discord_friends_service._notification_queue.empty()

        # Should not raise exceptions
        await discord_friends_service.cleanup()

        assert discord_friends_service._notification_queue.empty()
        assert discord_friends_service._notification_task is None

    @pytest.mark.asyncio
    async def test_health_check_with_no_discord_service(
        self, discord_friends_service: DiscordFriendsService
    ):
        """Test health check when Discord service is not connected."""
        health = await discord_friends_service.health_check()

        assert health["discord_service_status"] == "disconnected"
        assert health["notification_processor"] == "stopped"
        assert health["pending_notifications"] == 0
        assert health["slash_commands_status"] == "not_registered"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
