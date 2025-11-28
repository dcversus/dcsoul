"""
Unit tests for Robo-Friendship Tool.

Tests the LLM access tool for robo-friendship features including
rumor access, friendship management, and account linking.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.tools.robo_friendship_tool import RoboFriendshipTool
from src.core.types.robo_friendship_types import (
    AccountLinkError,
    FriendshipStatus,
    PlatformType,
    RoboFriendshipError,
)


class TestRoboFriendshipTool:
    """Test suite for RoboFriendshipTool."""

    @pytest.fixture
    def mock_service(self):
        """Mock robo-friendship service."""
        return AsyncMock()

    @pytest.fixture
    def tool(self, mock_service):
        """Create tool instance with mock service."""
        with patch(
            "src.core.tools.robo_friendship_tool.RoboFriendshipService",
            return_value=mock_service,
        ):
            return RoboFriendshipTool(user_id=123, is_admin=False)

    @pytest.fixture
    def admin_tool(self, mock_service):
        """Create admin tool instance."""
        with patch(
            "src.core.tools.robo_friendship_tool.RoboFriendshipService",
            return_value=mock_service,
        ):
            return RoboFriendshipTool(user_id=123, is_admin=True)

    @pytest.fixture
    def sample_friendship(self):
        """Sample friendship data."""
        return {
            "id": 1,
            "name": "Test Bot",
            "base_url": "https://testbot.example.com",
            "room_id": "room_123456",
            "platform": "web",
            "status": "active",
            "shared_room": True,
            "last_summary": "Latest summary from friend",
            "agent_vad_reaction": "Positive reaction",
            "block_reason": None,
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T12:00:00",
            "last_sync_at": "2024-01-01T06:00:00",
        }

    @pytest.fixture
    def sample_rumor(self):
        """Sample rumor data."""
        return {
            "id": 1,
            "friendship_id": 1,
            "room_id": "room_123",
            "room_name": "General Chat",
            "platform": "telegram",
            "last_summary": "Users discussed technology trends and AI developments",
            "agent_vad_reaction": "High engagement with positive sentiment",
            "shared_room": True,
            "timestamp": "2024-01-01T12:00:00",
            "created_at": "2024-01-01T12:00:00",
        }

    # Get Robo Friends Tests

    @pytest.mark.asyncio
    async def test_get_robo_friends_success(
        self, tool, mock_service, sample_friendship
    ):
        """Test successful retrieval of robo-friends."""
        mock_service.list_friendships.return_value = [MagicMock(**sample_friendship)]
        mock_service.get_stats.return_value = {
            "total_friends": 1,
            "active_friends": 1,
            "blocked_friends": 0,
            "pending_friends": 0,
            "total_rumors": 5,
        }

        result = await tool.get_robo_friends()

        assert result["total"] == 1
        assert result["hidden_count"] == 0
        assert len(result["friends"]) == 1
        assert result["friends"][0]["name"] == "Test Bot"
        mock_service.list_friendships.assert_called_once_with(status=None, limit=10)

    @pytest.mark.asyncio
    async def test_get_robo_friends_with_status_filter(self, tool, mock_service):
        """Test retrieval of robo-friends with status filter."""
        mock_service.list_friendships.return_value = []
        mock_service.get_stats.return_value = {
            "total_friends": 0,
            "active_friends": 0,
            "blocked_friends": 0,
            "pending_friends": 0,
            "total_rumors": 0,
        }

        await tool.get_robo_friends(status="active", limit=5)

        mock_service.list_friendships.assert_called_once_with(
            status=FriendshipStatus.ACTIVE, limit=5
        )

    @pytest.mark.asyncio
    async def test_get_robo_friends_invalid_status(self, tool, mock_service):
        """Test retrieval with invalid status."""
        mock_service.get_stats.return_value = {
            "total_friends": 0,
            "active_friends": 0,
            "blocked_friends": 0,
            "pending_friends": 0,
            "total_rumors": 0,
        }

        result = await tool.get_robo_friends(status="invalid")

        assert result["friends"] == []
        assert result["total"] == 0

    @pytest.mark.asyncio
    async def test_get_robo_friends_service_error(self, tool, mock_service):
        """Test handling of service errors."""
        mock_service.list_friendships.side_effect = Exception("Database error")

        with pytest.raises(RoboFriendshipError, match="Failed to get robo-friends"):
            await tool.get_robo_friends()

    # Get Rumors Tests

    @pytest.mark.asyncio
    async def test_get_rumors_success(self, tool, mock_service, sample_rumor):
        """Test successful retrieval of rumors."""
        mock_rumor = MagicMock(**sample_rumor)
        mock_service.get_rumors.return_value = [mock_rumor]

        result = await tool.get_rumors()

        assert len(result) == 1
        assert result[0]["room_name"] == "General Chat"
        assert result[0]["platform"] == "telegram"
        mock_service.get_rumors.assert_called_once_with(friendship_id=None)

    @pytest.mark.asyncio
    async def test_get_rumors_with_filters(self, tool, mock_service):
        """Test retrieval of rumors with filters."""
        mock_service.get_rumors.return_value = []

        await tool.get_rumors(
            friendship_id=1, platform="telegram", room_id="room_123", limit=10
        )

        mock_service.get_rumors.assert_called_once_with(friendship_id=1)

    @pytest.mark.asyncio
    async def test_get_rumors_invalid_platform(self, tool, mock_service):
        """Test retrieval with invalid platform."""
        mock_service.get_rumors.return_value = []

        result = await tool.get_rumors(platform="invalid")

        assert result == []

    @pytest.mark.asyncio
    async def test_get_rumors_service_error(self, tool, mock_service):
        """Test handling of service errors."""
        mock_service.get_rumors.side_effect = Exception("Database error")

        with pytest.raises(RoboFriendshipError, match="Failed to get rumors"):
            await tool.get_rumors()

    # Search Rumors Tests

    @pytest.mark.asyncio
    async def test_search_rumors_success(self, tool, mock_service, sample_rumor):
        """Test successful rumor search."""
        mock_rumor = MagicMock(**sample_rumor)
        mock_service.get_rumors.return_value = [mock_rumor]

        with patch.object(tool, "get_rumors") as mock_get_rumors:
            mock_get_rumors.return_value = [sample_rumor]

            result = await tool.search_rumors("technology")

            assert len(result) == 1
            assert "technology" in str(mock_get_rumors.call_args)

    @pytest.mark.asyncio
    async def test_search_rumors_no_results(self, tool):
        """Test rumor search with no results."""
        with patch.object(tool, "get_rumors") as mock_get_rumors:
            mock_get_rumors.return_value = []

            result = await tool.search_rumors("nonexistent")

            assert result == []

    @pytest.mark.asyncio
    async def test_search_rumors_with_platform_filter(self, tool):
        """Test rumor search with platform filter."""
        with patch.object(tool, "get_rumors") as mock_get_rumors:
            mock_get_rumors.return_value = []

            await tool.search_rumors("test", platform="telegram")

            mock_get_rumors.assert_called_once_with(platform="telegram", limit=100)

    # Account Linking Tests

    @pytest.mark.asyncio
    async def test_create_account_link_success(self, tool, mock_service):
        """Test successful account link creation."""
        mock_link_request = MagicMock()
        mock_link_request.pin_code = "123456"
        mock_link_request.expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
        mock_service.create_account_link.return_value = mock_link_request

        result = await tool.create_account_link("telegram", "123456789")

        assert result["success"] is True
        assert result["pin_code"] == "123456"
        assert "expires_at" in result
        mock_service.create_account_link.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_account_link_invalid_platform(self, tool):
        """Test account link creation with invalid platform."""
        result = await tool.create_account_link("invalid_platform")

        assert result["success"] is False
        assert "Invalid platform" in result["message"]
        assert result["pin_code"] is None

    @pytest.mark.asyncio
    async def test_create_account_link_service_error(self, tool, mock_service):
        """Test account link creation with service error."""
        mock_service.create_account_link.side_effect = AccountLinkError("Service error")

        result = await tool.create_account_link("telegram")

        assert result["success"] is False
        assert "Service error" in result["message"]

    @pytest.mark.asyncio
    async def test_verify_account_link_success(self, tool, mock_service):
        """Test successful account link verification."""
        mock_service.verify_account_link.return_value = True

        result = await tool.verify_account_link("123456")

        assert result["success"] is True
        assert "successful" in result["message"]
        assert result["pin_code"] == "123456"

    @pytest.mark.asyncio
    async def test_verify_account_link_failure(self, tool, mock_service):
        """Test account link verification failure."""
        mock_service.verify_account_link.return_value = False

        result = await tool.verify_account_link("999999")

        assert result["success"] is False
        assert "Invalid PIN code" in result["message"]

    @pytest.mark.asyncio
    async def test_verify_account_link_service_error(self, tool, mock_service):
        """Test account link verification with service error."""
        mock_service.verify_account_link.side_effect = Exception("Service error")

        result = await tool.verify_account_link("123456")

        assert result["success"] is False
        assert "Service error" in result["message"]

    @pytest.mark.asyncio
    async def test_get_linked_accounts_success(self, tool, mock_service):
        """Test successful retrieval of linked accounts."""
        mock_linked = MagicMock()
        mock_linked.id = 1
        mock_linked.platform = PlatformType.TELEGRAM
        mock_linked.platform_user_id = "123456789"
        mock_linked.is_primary = True
        mock_linked.linked_at = datetime.now(timezone.utc)
        mock_linked.last_used_at = None

        mock_service.get_linked_accounts.return_value = [mock_linked]

        result = await tool.get_linked_accounts()

        assert len(result) == 1
        assert result[0]["platform"] == "telegram"
        assert result[0]["is_primary"] is True

    # Admin-only Tests

    @pytest.mark.asyncio
    async def test_add_robo_friend_admin_success(
        self, admin_tool, mock_service, sample_friendship
    ):
        """Test successful addition of robo-friend by admin."""
        mock_friendship = MagicMock(**sample_friendship)
        mock_service.create_friendship.return_value = mock_friendship

        result = await admin_tool.add_robo_friend(
            "https://testbot.example.com", "Test Bot"
        )

        assert result["success"] is True
        assert "added successfully" in result["message"]
        assert result["friendship"] is not None

    @pytest.mark.asyncio
    async def test_add_robo_friend_non_admin(self, tool):
        """Test addition of robo-friend by non-admin."""
        result = await tool.add_robo_friend("https://testbot.example.com", "Test Bot")

        assert result["success"] is False
        assert "Admin access required" in result["message"]
        assert result["friendship"] is None

    @pytest.mark.asyncio
    async def test_remove_robo_friend_admin_success(self, admin_tool, mock_service):
        """Test successful removal of robo-friend by admin."""
        mock_service.delete_friendship.return_value = True

        result = await admin_tool.remove_robo_friend(1)

        assert result["success"] is True
        assert "removed successfully" in result["message"]

    @pytest.mark.asyncio
    async def test_remove_robo_friend_non_admin(self, tool):
        """Test removal of robo-friend by non-admin."""
        result = await tool.remove_robo_friend(1)

        assert result["success"] is False
        assert "Admin access required" in result["message"]

    @pytest.mark.asyncio
    async def test_block_robo_friend_admin_success(self, admin_tool, mock_service):
        """Test successful blocking of robo-friend by admin."""
        mock_service.block_friendship.return_value = True

        result = await admin_tool.block_robo_friend(1, "Test reason")

        assert result["success"] is True
        assert "blocked successfully" in result["message"]

    @pytest.mark.asyncio
    async def test_block_robo_friend_non_admin(self, tool):
        """Test blocking of robo-friend by non-admin."""
        result = await tool.block_robo_friend(1, "Test reason")

        assert result["success"] is False
        assert "Admin access required" in result["message"]

    @pytest.mark.asyncio
    async def test_unblock_robo_friend_admin_success(self, admin_tool, mock_service):
        """Test successful unblocking of robo-friend by admin."""
        mock_service.unblock_friendship.return_value = True

        result = await admin_tool.unblock_robo_friend(1)

        assert result["success"] is True
        assert "unblocked successfully" in result["message"]

    @pytest.mark.asyncio
    async def test_get_friendship_stats_admin_success(self, admin_tool, mock_service):
        """Test successful stats retrieval by admin."""
        mock_service.get_stats.return_value = {
            "total_friends": 5,
            "active_friends": 3,
            "blocked_friends": 1,
            "pending_friends": 1,
            "total_rumors": 10,
        }

        result = await admin_tool.get_friendship_stats()

        assert result["total_friends"] == 5
        assert result["active_friends"] == 3

    @pytest.mark.asyncio
    async def test_get_friendship_stats_non_admin(self, tool):
        """Test stats retrieval by non-admin."""
        with pytest.raises(RoboFriendshipError, match="Admin access required"):
            await tool.get_friendship_stats()

    # Tool Definitions Tests

    def test_get_tool_definitions_user(self, tool):
        """Test tool definitions for regular user."""
        definitions = tool.get_tool_definitions()

        tool_names = [d["function"]["name"] for d in definitions]

        # User should have access to basic tools
        assert "get_robo_friends" in tool_names
        assert "get_rumors" in tool_names
        assert "search_rumors" in tool_names
        assert "create_account_link" in tool_names
        assert "verify_account_link" in tool_names
        assert "get_linked_accounts" in tool_names

        # User should NOT have access to admin tools
        assert "add_robo_friend" not in tool_names
        assert "remove_robo_friend" not in tool_names
        assert "block_robo_friend" not in tool_names

    def test_get_tool_definitions_admin(self, admin_tool):
        """Test tool definitions for admin user."""
        definitions = admin_tool.get_tool_definitions()

        tool_names = [d["function"]["name"] for d in definitions]

        # Admin should have access to all tools
        assert "get_robo_friends" in tool_names
        assert "add_robo_friend" in tool_names
        assert "remove_robo_friend" in tool_names
        assert "block_robo_friend" in tool_names
        assert "unblock_robo_friend" in tool_names
        assert "get_friendship_stats" in tool_names

    # Execute Tool Tests

    @pytest.mark.asyncio
    async def test_execute_tool_success(self, tool, mock_service):
        """Test successful tool execution."""
        mock_service.list_friendships.return_value = []
        mock_service.get_stats.return_value = {
            "total_friends": 0,
            "active_friends": 0,
            "blocked_friends": 0,
            "pending_friends": 0,
            "total_rumors": 0,
        }

        result = await tool.execute_tool("get_robo_friends", {})

        assert result is not None
        assert "friends" in result

    @pytest.mark.asyncio
    async def test_execute_tool_unknown_tool(self, tool):
        """Test execution of unknown tool."""
        with pytest.raises(ValueError, match="Unknown tool"):
            await tool.execute_tool("unknown_tool", {})

    # Required Methods Tests (from specification)

    @pytest.mark.asyncio
    async def test_initiate_robofriendship_success(
        self, admin_tool, mock_service, sample_friendship
    ):
        """Test successful robo-friendship initiation."""
        mock_service.send_handshake.return_value = True
        mock_service.create_friendship.return_value = MagicMock(**sample_friendship)

        result = await admin_tool.initiate_robofriendship(
            user_id=123, base_url="https://testbot.example.com", name="TestBot"
        )

        assert result["success"] is True
        assert "Robo-friendship initiated with TestBot" in result["message"]
        assert result["friendship"] is not None
        mock_service.send_handshake.assert_called_once_with(
            "https://testbot.example.com", "TestBot"
        )
        mock_service.create_friendship.assert_called_once_with(
            {
                "name": "TestBot",
                "base_url": "https://testbot.example.com",
                "platform": PlatformType.WEB,
            }
        )

    @pytest.mark.asyncio
    async def test_initiate_robofriendship_non_admin(self, tool):
        """Test robo-friendship initiation by non-admin user."""
        result = await tool.initiate_robofriendship(
            user_id=123, base_url="https://testbot.example.com", name="TestBot"
        )

        assert result["success"] is False
        assert "Admin access required" in result["message"]
        assert result["friendship"] is None

    @pytest.mark.asyncio
    async def test_initiate_robofriendship_handshake_failure(
        self, admin_tool, mock_service
    ):
        """Test robo-friendship initiation with handshake failure."""
        mock_service.send_handshake.return_value = False

        result = await admin_tool.initiate_robofriendship(
            user_id=123, base_url="https://testbot.example.com", name="TestBot"
        )

        assert result["success"] is False
        assert "Failed to send handshake" in result["message"]
        assert result["friendship"] is None

    @pytest.mark.asyncio
    async def test_remove_robofriendship_success(self, admin_tool, mock_service):
        """Test successful robo-friendship removal."""
        mock_service.delete_friendship.return_value = True

        result = await admin_tool.remove_robofriendship(user_id=123, friend_id="1")

        assert result["success"] is True
        assert "Robo-friendship removed successfully" in result["message"]
        mock_service.delete_friendship.assert_called_once_with(1)

    @pytest.mark.asyncio
    async def test_remove_robofriendship_non_admin(self, tool):
        """Test robo-friendship removal by non-admin user."""
        result = await tool.remove_robofriendship(user_id=123, friend_id="1")

        assert result["success"] is False
        assert "Admin access required" in result["message"]

    @pytest.mark.asyncio
    async def test_remove_robofriendship_invalid_id(self, admin_tool):
        """Test robo-friendship removal with invalid ID."""
        result = await admin_tool.remove_robofriendship(
            user_id=123, friend_id="invalid"
        )

        assert result["success"] is False
        assert "Invalid friendship ID format" in result["message"]

    @pytest.mark.asyncio
    async def test_block_robofriend_success(self, admin_tool, mock_service):
        """Test successful robo-friend blocking."""
        mock_service.block_friendship.return_value = True

        result = await admin_tool.block_robofriend(
            user_id=123, friend_id="1", reason="Test reason"
        )

        assert result["success"] is True
        assert "Robo-friend blocked successfully" in result["message"]
        mock_service.block_friendship.assert_called_once_with(1, "Test reason")

    @pytest.mark.asyncio
    async def test_block_robofriend_non_admin(self, tool):
        """Test robo-friend blocking by non-admin user."""
        result = await tool.block_robofriend(
            user_id=123, friend_id="1", reason="Test reason"
        )

        assert result["success"] is False
        assert "Admin access required" in result["message"]

    @pytest.mark.asyncio
    async def test_unblock_robofriend_success(self, admin_tool, mock_service):
        """Test successful robo-friend unblocking."""
        mock_service.unblock_friendship.return_value = True

        result = await admin_tool.unblock_robofriend(user_id=123, friend_id="1")

        assert result["success"] is True
        assert "Robo-friend unblocked successfully" in result["message"]
        mock_service.unblock_friendship.assert_called_once_with(1)

    @pytest.mark.asyncio
    async def test_unblock_robofriend_non_admin(self, tool):
        """Test robo-friend unblocking by non-admin user."""
        result = await tool.unblock_robofriend(user_id=123, friend_id="1")

        assert result["success"] is False
        assert "Admin access required" in result["message"]

    @pytest.mark.asyncio
    async def test_get_rumors_for_user_success(self, tool, mock_service, sample_rumor):
        """Test successful rumors retrieval for specific user."""
        mock_rumor = MagicMock(**sample_rumor)
        mock_service.get_rumors.return_value = [mock_rumor]

        result = await tool.get_rumors(user_id=123)

        assert isinstance(result, list)
        assert len(result) == 1
        assert result[0]["id"] == 1
        assert result[0]["room_name"] == "General Chat"
        assert result[0]["platform"] == "telegram"
        mock_service.get_rumors.assert_called_once_with()

    @pytest.mark.asyncio
    async def test_get_rumors_for_user_empty(self, tool, mock_service):
        """Test rumors retrieval when no rumors exist."""
        mock_service.get_rumors.return_value = []

        result = await tool.get_rumors(user_id=123)

        assert isinstance(result, list)
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_get_rumors_for_user_service_error(self, tool, mock_service):
        """Test rumors retrieval with service error."""
        mock_service.get_rumors.side_effect = Exception("Service error")

        with pytest.raises(
            RoboFriendshipError, match="Failed to get rumors for user 123"
        ):
            await tool.get_rumors(user_id=123)

    @pytest.mark.asyncio
    async def test_sync_with_robofriend_success(
        self, admin_tool, mock_service, sample_friendship, sample_rumor
    ):
        """Test successful robo-friend synchronization."""
        mock_friendship = MagicMock(**sample_friendship)
        mock_service.get_friendship.return_value = mock_friendship
        mock_service.update_friendship.return_value = mock_friendship
        mock_service.get_rumors.return_value = [MagicMock(**sample_rumor)]

        result = await admin_tool.sync_with_robofriend(friend_id="1")

        assert result["success"] is True
        assert "Synced with Test Bot" in result["message"]
        assert result["synced_rumors"] == 1
        assert "last_sync_at" in result
        mock_service.get_friendship.assert_called_once_with(1)
        mock_service.update_friendship.assert_called_once()
        mock_service.get_rumors.assert_called_once_with(1)

    @pytest.mark.asyncio
    async def test_sync_with_robofriend_non_admin(self, tool):
        """Test robo-friend synchronization by non-admin user."""
        result = await tool.sync_with_robofriend(friend_id="1")

        assert result["success"] is False
        assert "Admin access required" in result["message"]

    @pytest.mark.asyncio
    async def test_sync_with_robofriend_not_found(self, admin_tool, mock_service):
        """Test robo-friend synchronization when friendship not found."""
        mock_service.get_friendship.return_value = None

        result = await admin_tool.sync_with_robofriend(friend_id="999")

        assert result["success"] is False
        assert "Robo-friend not found" in result["message"]

    @pytest.mark.asyncio
    async def test_sync_with_robofriend_invalid_id(self, admin_tool):
        """Test robo-friend synchronization with invalid ID."""
        result = await admin_tool.sync_with_robofriend(friend_id="invalid")

        assert result["success"] is False
        assert "Invalid friendship ID format" in result["message"]

    # Test required methods are in tool definitions

    def test_tool_definitions_includes_required_methods(self, admin_tool):
        """Test that tool definitions include all required methods from specification."""
        definitions = admin_tool.get_tool_definitions()
        method_names = [tool_def["function"]["name"] for tool_def in definitions]

        required_methods = [
            "initiate_robofriendship",
            "remove_robofriendship",
            "block_robofriend",
            "unblock_robofriend",
            "get_rumors",
            "sync_with_robofriend",
        ]

        for method in required_methods:
            assert method in method_names, (
                f"Required method {method} not found in tool definitions"
            )

    def test_required_methods_admin_only_descriptions(self, admin_tool):
        """Test that required admin methods have proper admin-only descriptions."""
        definitions = admin_tool.get_tool_definitions()

        admin_methods = [
            "initiate_robofriendship",
            "remove_robofriendship",
            "block_robofriend",
            "unblock_robofriend",
            "sync_with_robofriend",
        ]

        for tool_def in definitions:
            name = tool_def["function"]["name"]
            if name in admin_methods:
                description = tool_def["function"]["description"]
                assert "admin only" in description.lower(), (
                    f"Admin method {name} should indicate admin-only access"
                )

    def test_get_rumors_method_available_for_all_users(self, admin_tool, tool):
        """Test that get_rumors method is available for both admin and non-admin users."""
        admin_definitions = admin_tool.get_tool_definitions()
        user_definitions = tool.get_tool_definitions()

        admin_method_names = [
            tool_def["function"]["name"] for tool_def in admin_definitions
        ]
        user_method_names = [
            tool_def["function"]["name"] for tool_def in user_definitions
        ]

        assert "get_rumors" in admin_method_names, (
            "get_rumors should be available for admin users"
        )
        assert "get_rumors" in user_method_names, (
            "get_rumors should be available for non-admin users"
        )

    # Helper Method Tests

    def test_format_friendship(self, tool, sample_friendship):
        """Test friendship formatting."""
        # Create a mock friendship object
        mock_friendship = MagicMock()
        mock_friendship.id = sample_friendship["id"]
        mock_friendship.name = sample_friendship["name"]
        mock_friendship.base_url = sample_friendship["base_url"]
        mock_friendship.room_id = sample_friendship["room_id"]
        mock_friendship.platform = PlatformType.WEB
        mock_friendship.status = FriendshipStatus.ACTIVE
        mock_friendship.shared_room = sample_friendship["shared_room"]
        mock_friendship.last_summary = sample_friendship["last_summary"]
        mock_friendship.agent_vad_reaction = sample_friendship["agent_vad_reaction"]
        mock_friendship.block_reason = sample_friendship["block_reason"]
        mock_friendship.created_at = datetime.fromisoformat(
            sample_friendship["created_at"]
        )
        mock_friendship.updated_at = datetime.fromisoformat(
            sample_friendship["updated_at"]
        )
        mock_friendship.last_sync_at = datetime.fromisoformat(
            sample_friendship["last_sync_at"]
        )

        result = tool._format_friendship(mock_friendship)

        assert result["id"] == 1
        assert result["name"] == "Test Bot"
        assert result["platform"] == "web"
        assert result["status"] == "active"
