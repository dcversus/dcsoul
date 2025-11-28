"""
Unit tests for MCP command handlers.

Tests cover:
- /mcp overview command
- /mcp tools command
- /mcp servers command
- /mcp health command
- /mcp stats command
- /add_mcp admin command
- /remove_mcp admin command
- /update_mcp admin command
- Access control validation
- Error handling
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.types import Message, User

from src.api.handlers.mcp_commands import (
    cmd_add_mcp,
    cmd_mcp_health,
    cmd_mcp_overview,
    cmd_mcp_servers,
    cmd_mcp_stats,
    cmd_mcp_tools,
    cmd_remove_mcp,
    cmd_update_mcp,
    format_server_info,
    format_tool_info,
    is_admin,
)
from src.core.types.mcp_types import (
    MCPCategory,
    MCPHealthCheck,
    MCPServer,
    MCPServerConfig,
    MCPServerStatus,
    MCPStatistics,
    MCPTool,
    MCPToolStatus,
)


@pytest.fixture
def mock_admin_user():
    """Create a mock admin user."""
    user = MagicMock(spec=User)
    user.id = 123456789
    return user


@pytest.fixture
def mock_regular_user():
    """Create a mock regular user."""
    user = MagicMock(spec=User)
    user.id = 987654321
    return user


@pytest.fixture
def mock_message(mock_admin_user):
    """Create a mock message."""
    message = MagicMock(spec=Message)
    message.from_user = mock_admin_user
    message.text = "/mcp"
    message.reply = AsyncMock()
    return message


@pytest.fixture
def mock_mcp_manager():
    """Create a mock MCP manager."""
    return MagicMock(spec=MCPTool)


@pytest.fixture
def sample_server():
    """Create a sample MCP server."""
    config = MCPServerConfig(
        name="test_server",
        command="npx",
        args=["@test/server"],
        description="Test MCP server",
        enabled=True,
    )
    return MCPServer(name="test_server", config=config, status=MCPServerStatus.ACTIVE)


@pytest.fixture
def sample_tool():
    """Create a sample MCP tool."""
    return MCPTool(
        name="test_tool",
        description="A test tool for testing",
        server_name="test_server",
        parameters=[],
        status=MCPToolStatus.ENABLED,
        category=MCPCategory.OTHER,
    )


@pytest.fixture
def sample_health_check():
    """Create a sample health check."""
    return MCPHealthCheck(
        healthy=True,
        total_servers=3,
        active_servers=2,
        total_tools=10,
        enabled_tools=8,
        last_check=datetime.now(timezone.utc),
        issues=None,
    )


@pytest.fixture
def sample_statistics():
    """Create a sample statistics."""
    return MCPStatistics(
        total_executions=100,
        successful_executions=85,
        failed_executions=15,
        average_execution_time_ms=2500.0,
        most_used_tools=["tool1", "tool2", "tool3"],
        category_usage={MCPCategory.OTHER: 50, MCPCategory.AUTOMATION: 30},
        server_usage={"server1": 60, "server2": 40},
        last_24h_executions=25,
        last_7d_executions=80,
    )


class TestHelperFunctions:
    """Test helper functions."""

    def test_is_admin_admin_user(self, mock_admin_user):
        """Test is_admin with admin user."""
        with patch.dict("os.environ", {"TG_ADMIN_IDS": "123456789,987654321"}):
            assert is_admin(mock_admin_user.id) is True

    def test_is_admin_regular_user(self, mock_regular_user):
        """Test is_admin with regular user."""
        with patch.dict("os.environ", {"TG_ADMIN_IDS": "123456789,987654321"}):
            assert is_admin(mock_regular_user.id) is True

    def test_is_admin_non_admin_user(self):
        """Test is_admin with non-admin user."""
        with patch.dict("os.environ", {"TG_ADMIN_IDS": "123456789,987654321"}):
            assert is_admin(555555555) is False

    def test_is_admin_empty_admin_ids(self, mock_admin_user):
        """Test is_admin with empty admin IDs."""
        with patch.dict("os.environ", {"TG_ADMIN_IDS": ""}, clear=True):
            assert is_admin(mock_admin_user.id) is False

    def test_format_tool_info(self):
        """Test tool info formatting."""
        result = format_tool_info(
            "test_tool", "A test tool", "test_server", MCPCategory.AUTOMATION
        )

        assert "⚡" in result  # Category icon
        assert "<b>test_tool</b>" in result
        assert "A test tool" in result
        assert "test_server" in result

    def test_format_server_info(self):
        """Test server info formatting."""
        result = format_server_info("test_server", "active", "A test server")

        assert "🟢" in result  # Status icon
        assert "<b>test_server</b>" in result
        assert "A test server" in result
        assert "Active" in result

    def test_format_server_info_with_error(self):
        """Test server info formatting with error."""
        result = format_server_info(
            "test_server", "error", "A test server", "Connection failed"
        )

        assert "🔴" in result  # Status icon
        assert "Connection failed" in result


class TestMCPOverviewCommand:
    """Test /mcp overview command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_overview_success(
        self,
        mock_get_manager,
        mock_message,
        mock_mcp_manager,
        sample_server,
        sample_tool,
    ):
        """Test successful MCP overview."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = [sample_server]
        mock_mcp_manager.list_tools.return_value = [sample_tool]

        await cmd_mcp_overview(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args
        assert "MCP (Model Context Protocol) System" in call_args[0][0]
        assert "System Overview" in call_args[0][0]
        assert "1/1 active" in call_args[0][0]
        assert "1/1 enabled" in call_args[0][0]

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_overview_with_admin_commands(
        self,
        mock_get_manager,
        mock_message,
        mock_mcp_manager,
        sample_server,
        sample_tool,
    ):
        """Test MCP overview shows admin commands for admin."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = [sample_server]
        mock_mcp_manager.list_tools.return_value = [sample_tool]

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_mcp_overview(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Admin Commands" in call_args
        assert "/add_mcp" in call_args
        assert "/remove_mcp" in call_args
        assert "/update_mcp" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_overview_no_servers(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP overview with no servers."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = []
        mock_mcp_manager.list_tools.return_value = []

        await cmd_mcp_overview(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "0/0 active" in call_args
        assert "0/0 enabled" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_overview_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP overview error handling."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.side_effect = Exception("Database error")

        await cmd_mcp_overview(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error retrieving MCP overview" in call_args
        assert "Database error" in call_args


class TestMCPToolsCommand:
    """Test /mcp tools command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_tools_success(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_tool
    ):
        """Test successful MCP tools listing."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_tools.return_value = [sample_tool]

        await cmd_mcp_tools(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args[0][0]
        assert "Available MCP Tools" in call_args
        assert "test_tool" in call_args
        assert "A test tool" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_tools_no_tools(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP tools with no tools."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_tools.return_value = []

        await cmd_mcp_tools(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "No MCP tools are currently available" in call_args
        assert "Use /mcp servers to check server status" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_tools_multiple_categories(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP tools with multiple categories."""
        tool1 = MCPTool(
            name="tool1",
            description="Tool 1",
            server_name="server1",
            parameters=[],
            status=MCPToolStatus.ENABLED,
            category=MCPCategory.AUTOMATION,
        )
        tool2 = MCPTool(
            name="tool2",
            description="Tool 2",
            server_name="server2",
            parameters=[],
            status=MCPToolStatus.ENABLED,
            category=MCPCategory.CONTEXT,
        )

        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_tools.return_value = [tool1, tool2]

        await cmd_mcp_tools(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Automation" in call_args
        assert "Context Analysis" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_tools_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP tools error handling."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_tools.side_effect = Exception("Service error")

        await cmd_mcp_tools(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error retrieving MCP tools" in call_args
        assert "Service error" in call_args


class TestMCPServersCommand:
    """Test /mcp servers command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_servers_success(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_server
    ):
        """Test successful MCP servers listing."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = [sample_server]
        mock_mcp_manager.list_tools.return_value = []

        await cmd_mcp_servers(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args[0][0]
        assert "MCP Servers" in call_args
        assert "test_server" in call_args
        assert "Test MCP server" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_servers_no_servers(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP servers with no servers."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = []

        await cmd_mcp_servers(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "No MCP servers are configured" in call_args
        assert "add servers using /add_mcp" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_servers_with_error_status(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP servers with error status."""
        error_server = MCPServer(
            name="error_server",
            config=MCPServerConfig(
                name="error_server",
                command="npx",
                args=["@error/server"],
                description="Error server",
                enabled=True,
            ),
            status=MCPServerStatus.ERROR,
            error_message="Connection timeout",
        )

        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = [error_server]
        mock_mcp_manager.list_tools.return_value = []

        await cmd_mcp_servers(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Connection timeout" in call_args
        assert "0 Active" in call_args
        assert "1 Error" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_servers_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP servers error handling."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.side_effect = Exception("Network error")

        await cmd_mcp_servers(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error retrieving MCP servers" in call_args
        assert "Network error" in call_args


class TestMCPHealthCommand:
    """Test /mcp health command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_health_healthy(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_health_check
    ):
        """Test MCP health when system is healthy."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_health_check.return_value = sample_health_check

        await cmd_mcp_health(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args[0][0]
        assert "MCP System Health Check" in call_args
        assert "Overall Status: Healthy" in call_args
        assert "2/3 active" in call_args
        assert "8/10 enabled" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_health_with_issues(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP health when there are issues."""
        unhealthy_health = MCPHealthCheck(
            healthy=False,
            total_servers=3,
            active_servers=1,
            total_tools=10,
            enabled_tools=5,
            last_check=datetime.now(timezone.utc),
            issues=["Server 'test_server' is not responding", "Tool timeout detected"],
        )

        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_health_check.return_value = unhealthy_health

        await cmd_mcp_health(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Overall Status: Issues Detected" in call_args
        assert "Server 'test_server' is not responding" in call_args
        assert "Tool timeout detected" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_health_admin_suggestions(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP health shows admin suggestions for admin users."""
        unhealthy_health = MCPHealthCheck(
            healthy=False,
            total_servers=3,
            active_servers=1,
            total_tools=10,
            enabled_tools=5,
            last_check=datetime.now(timezone.utc),
            issues=["Server issues"],
        )

        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_health_check.return_value = unhealthy_health

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_mcp_health(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Suggested Actions" in call_args
        assert "/update_mcp" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_health_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP health error handling."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_health_check.side_effect = Exception("Health check failed")

        await cmd_mcp_health(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error performing health check" in call_args
        assert "Health check failed" in call_args


class TestMCPStatsCommand:
    """Test /mcp stats command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_stats_success(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_statistics
    ):
        """Test successful MCP stats display."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_statistics.return_value = sample_statistics

        await cmd_mcp_stats(mock_message)

        mock_message.reply.assert_called_once()
        call_args = mock_message.reply.call_args[0][0]
        assert "MCP Usage Statistics" in call_args
        assert "Total executions: 100" in call_args
        assert "Success rate: 85.0%" in call_args
        assert "tool1" in call_args
        assert "server1: 60 executions" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_stats_no_executions(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP stats with no executions."""
        empty_stats = MCPStatistics(
            total_executions=0,
            successful_executions=0,
            failed_executions=0,
            average_execution_time_ms=0.0,
            most_used_tools=[],
            category_usage={},
            server_usage={},
            last_24h_executions=0,
            last_7d_executions=0,
        )

        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_statistics.return_value = empty_stats

        await cmd_mcp_stats(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Total executions: 0" in call_args
        assert "Success rate: 0.0%" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_mcp_stats_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test MCP stats error handling."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_statistics.side_effect = Exception("Stats service error")

        await cmd_mcp_stats(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error retrieving statistics" in call_args
        assert "Stats service error" in call_args


class TestAddMCPCommand:
    """Test /add_mcp command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_add_mcp_non_admin_denied(self, mock_get_manager, mock_regular_user):
        """Test add MCP command denied for non-admin."""
        mock_message = MagicMock(spec=Message)
        mock_message.from_user = mock_regular_user
        mock_message.text = "/add_mcp test command test server"
        mock_message.reply = AsyncMock()

        await cmd_add_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Access Denied" in call_args
        assert "only available to administrators" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_add_mcp_invalid_format(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test add MCP command with invalid format."""
        mock_message.text = "/add_mcp test"  # Missing arguments

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_add_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Invalid Command Format" in call_args
        assert "Usage: /add_mcp" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_add_mcp_server_exists(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_server
    ):
        """Test add MCP command when server already exists."""
        mock_message.text = "/add_mcp npx existing_server Existing server"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = sample_server

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_add_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Server Already Exists" in call_args
        assert "existing_server" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_add_mcp_feature_not_implemented(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test add MCP command shows not implemented message."""
        mock_message.text = "/add_mcp npx new_server New server description"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = None

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_add_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Feature Not Yet Implemented" in call_args
        assert ".mcp.json configuration file" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_add_mcp_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test add MCP command error handling."""
        mock_message.text = "/add_mcp npx new_server New server"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.side_effect = Exception("Service error")

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_add_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error adding MCP server" in call_args
        assert "Service error" in call_args


class TestRemoveMCPCommand:
    """Test /remove_mcp command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_remove_mcp_non_admin_denied(
        self, mock_get_manager, mock_regular_user
    ):
        """Test remove MCP command denied for non-admin."""
        mock_message = MagicMock(spec=Message)
        mock_message.from_user = mock_regular_user
        mock_message.text = "/remove_mcp test_server"
        mock_message.reply = AsyncMock()

        await cmd_remove_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Access Denied" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_remove_mcp_invalid_format(self, mock_get_manager, mock_message):
        """Test remove MCP command with invalid format."""
        mock_message.text = "/remove_mcp"  # Missing server name

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_remove_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Invalid Command Format" in call_args
        assert "Usage: /remove_mcp" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_remove_mcp_server_not_found(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test remove MCP command when server not found."""
        mock_message.text = "/remove_mcp nonexistent_server"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = None

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_remove_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Server Not Found" in call_args
        assert "nonexistent_server" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_remove_mcp_feature_not_implemented(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_server
    ):
        """Test remove MCP command shows not implemented message."""
        mock_message.text = "/remove_mcp test_server"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = sample_server

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_remove_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Feature Not Yet Implemented" in call_args
        assert ".mcp.json configuration file" in call_args


class TestUpdateMCPCommand:
    """Test /update_mcp command."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_non_admin_denied(
        self, mock_get_manager, mock_regular_user
    ):
        """Test update MCP command denied for non-admin."""
        mock_message = MagicMock(spec=Message)
        mock_message.from_user = mock_regular_user
        mock_message.text = "/update_mcp test_server enable"
        mock_message.reply = AsyncMock()

        await cmd_update_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Access Denied" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_invalid_format(self, mock_get_manager, mock_message):
        """Test update MCP command with invalid format."""
        mock_message.text = "/update_mcp test_server"  # Missing action

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Invalid Command Format" in call_args
        assert "Usage: /update_mcp" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_invalid_action(self, mock_get_manager, mock_message):
        """Test update MCP command with invalid action."""
        mock_message.text = "/update_mcp test_server restart"

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Invalid Action" in call_args
        assert "must be either 'enable' or 'disable'" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_server_not_found(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test update MCP command when server not found."""
        mock_message.text = "/update_mcp nonexistent_server enable"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = None

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Server Not Found" in call_args
        assert "nonexistent_server" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_enable_success(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_server
    ):
        """Test successful server enable."""
        mock_message.text = "/update_mcp test_server enable"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = sample_server

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.message = "Server enabled successfully"
        mock_mcp_manager.enable_server.return_value = mock_result

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        mock_mcp_manager.enable_server.assert_called_once_with("test_server")
        call_args = mock_message.reply.call_args[0][0]
        assert "Server Enabled Successfully" in call_args
        assert "Server enabled successfully" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_disable_success(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_server
    ):
        """Test successful server disable."""
        mock_message.text = "/update_mcp test_server disable"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = sample_server

        mock_result = MagicMock()
        mock_result.success = True
        mock_result.message = "Server disabled successfully"
        mock_mcp_manager.disable_server.return_value = mock_result

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        mock_mcp_manager.disable_server.assert_called_once_with("test_server")
        call_args = mock_message.reply.call_args[0][0]
        assert "Server Disabled Successfully" in call_args
        assert "Server disabled successfully" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_enable_failure(
        self, mock_get_manager, mock_message, mock_mcp_manager, sample_server
    ):
        """Test failed server enable."""
        mock_message.text = "/update_mcp test_server enable"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.return_value = sample_server

        mock_result = MagicMock()
        mock_result.success = False
        mock_result.message = "Failed to enable server"
        mock_mcp_manager.enable_server.return_value = mock_result

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Failed to Enable Server" in call_args
        assert "Failed to enable server" in call_args

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_update_mcp_error_handling(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test update MCP command error handling."""
        mock_message.text = "/update_mcp test_server enable"
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.get_server.side_effect = Exception("Service error")

        with patch("src.api.handlers.mcp_commands.is_admin", return_value=True):
            await cmd_update_mcp(mock_message)

        call_args = mock_message.reply.call_args[0][0]
        assert "Error updating MCP server" in call_args
        assert "Service error" in call_args


class TestIntegration:
    """Integration tests for MCP commands."""

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_admin_access_control(
        self, mock_get_manager, mock_regular_user, mock_mcp_manager
    ):
        """Test that admin commands properly check access control."""
        mock_message = MagicMock(spec=Message)
        mock_message.from_user = mock_regular_user
        mock_message.text = "/add_mcp test command test"
        mock_message.reply = AsyncMock()

        # Test all admin commands deny access to non-admin
        commands = [cmd_add_mcp, cmd_remove_mcp, cmd_update_mcp]

        for cmd in commands:
            await cmd(mock_message)
            call_args = mock_message.reply.call_args[0][0]
            assert "Access Denied" in call_args
            mock_message.reply.reset_mock()

    @patch("src.api.handlers.mcp_commands.get_mcp_tool")
    async def test_commands_use_html_parsing(
        self, mock_get_manager, mock_message, mock_mcp_manager
    ):
        """Test that all commands use HTML parsing mode."""
        mock_get_manager.return_value = mock_mcp_manager
        mock_mcp_manager.list_servers.return_value = []
        mock_mcp_manager.list_tools.return_value = []

        commands = [
            cmd_mcp_overview,
            cmd_mcp_tools,
            cmd_mcp_servers,
        ]

        for cmd in commands:
            await cmd(mock_message)
            call_kwargs = mock_message.reply.call_args[1]
            assert call_kwargs.get("parse_mode") == "HTML"
            mock_message.reply.reset_mock()
