"""Unit tests for MCP Tool class.

Tests MCP server and tool management functionality with proper access control.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.services.auth_service import AuthService
from src.core.tools.mcp_tool import MCPTool, get_mcp_tool


class TestMCPTool:
    """Test cases for MCPTool class."""

    @pytest.fixture
    def mcp_tool(self):
        """Create MCPTool instance for testing."""
        return MCPTool()

    @pytest.fixture
    def admin_user_id(self):
        """Admin user ID for testing."""
        return 12345

    @pytest.fixture
    def regular_user_id(self):
        """Regular user ID for testing."""
        return 67890

    @pytest.fixture
    def mock_mcp_server(self):
        """Mock MCP server instance."""
        mock_server = AsyncMock()
        mock_server.get_tools_for_user.return_value = [
            {
                "name": "view_memory",
                "description": "View stored memories (admin only)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "user_id": {"type": "integer"},
                        "limit": {"type": "integer"},
                    },
                },
                "admin_only": True,
            },
            {
                "name": "update_memory",
                "description": "Update or delete memories (admin only)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "memory_id": {"type": "integer"},
                        "action": {"type": "string"},
                    },
                },
                "admin_only": True,
            },
        ]
        return mock_server

    @pytest.fixture
    def mock_auth_service(self):
        """Mock AuthService instance."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        return mock_auth

    def test_init(self):
        """Test MCPTool initialization."""
        mcp_tool = MCPTool()

        assert mcp_tool.auth_service is not None
        assert isinstance(mcp_tool.auth_service, AuthService)
        assert mcp_tool.mcp_server is not None

    def test_singleton(self):
        """Test that get_mcp_tool returns singleton instance."""
        tool1 = get_mcp_tool()
        tool2 = get_mcp_tool()

        assert tool1 is tool2
        assert isinstance(tool1, MCPTool)

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_check_admin_access_success(self, mock_get_server, mock_auth_class):
        """Test admin access check success."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        admin_id = 12345

        # Should not raise exception for admin
        mcp_tool._check_admin_access(admin_id)

        mock_auth.is_admin.assert_called_once_with(admin_id)

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_check_admin_access_failure(self, mock_get_server, mock_auth_class):
        """Test admin access check failure."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = False
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        regular_user_id = 67890

        # Should raise PermissionError for non-admin
        with pytest.raises(
            PermissionError, match="MCP tool operations require admin privileges"
        ):
            mcp_tool._check_admin_access(regular_user_id)

        mock_auth.is_admin.assert_called_once_with(regular_user_id)

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_list_mcp_servers_success(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test successful MCP server listing."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_tools = [
            {"name": "tool1", "admin_only": True},
            {"name": "tool2", "admin_only": False},
        ]
        mock_server.get_tools_for_user.return_value = mock_tools
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.list_mcp_servers(admin_user_id)

        assert isinstance(result, list)
        assert len(result) == 1

        server = result[0]
        assert server["id"] == "builtin"
        assert server["name"] == "Built-in MCP Server"
        assert server["status"] == "active"
        assert server["tool_count"] == 2
        assert server["enabled"] is True
        assert server["url"] == "builtin://local"
        assert server["category"] == "admin"

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_list_mcp_servers_non_admin(
        self, mock_get_server, mock_auth_class, regular_user_id
    ):
        """Test MCP server listing by non-admin user."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = False
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()

        with pytest.raises(
            PermissionError, match="MCP tool operations require admin privileges"
        ):
            await mcp_tool.list_mcp_servers(regular_user_id)

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_get_mcp_tools_success(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test successful MCP tools retrieval."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_tools = [
            {
                "name": "view_memory",
                "description": "View stored memories",
                "parameters": {"type": "object"},
                "admin_only": True,
            },
            {
                "name": "update_memory",
                "description": "Update memories",
                "parameters": {"type": "object"},
                "admin_only": False,
            },
        ]
        mock_server.get_tools_for_user.return_value = mock_tools
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.get_mcp_tools(admin_user_id, "builtin")

        assert result["server_id"] == "builtin"
        assert result["server_name"] == "Built-in MCP Server"
        assert result["tool_count"] == 2
        assert result["status"] == "active"
        assert len(result["tools"]) == 2

        # Check first tool
        tool1 = result["tools"][0]
        assert tool1["name"] == "view_memory"
        assert tool1["description"] == "View stored memories"
        assert tool1["admin_only"] is True
        assert tool1["enabled"] is True
        assert tool1["category"] == "admin"

        # Check second tool
        tool2 = result["tools"][1]
        assert tool2["name"] == "update_memory"
        assert tool2["category"] == "general"

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_get_mcp_tools_invalid_server(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test MCP tools retrieval with invalid server ID."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()

        with pytest.raises(ValueError, match="Unknown server_id: invalid_server"):
            await mcp_tool.get_mcp_tools(admin_user_id, "invalid_server")

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_execute_mcp_tool_success(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test successful MCP tool execution."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_server.execute_tool.return_value = {
            "success": True,
            "data": [{"id": 1, "content": "test memory"}],
            "message": "Tool executed successfully",
        }
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        args = {"user_id": 123, "limit": 10}
        result = await mcp_tool.execute_mcp_tool(
            admin_user_id, "builtin", "view_memory", args
        )

        assert result["success"] is True
        assert result["tool_name"] == "view_memory"
        assert result["server_id"] == "builtin"
        assert result["message"] == "Tool executed successfully"
        assert result["data"] == [{"id": 1, "content": "test memory"}]

        mock_server.execute_tool.assert_called_once_with(
            tool_name="view_memory",
            arguments=args,
            user_id=admin_user_id,
        )

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_execute_mcp_tool_failure(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test MCP tool execution failure."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_server.execute_tool.return_value = {
            "success": False,
            "error": "Tool execution failed",
        }
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        args = {"invalid": "args"}
        result = await mcp_tool.execute_mcp_tool(
            admin_user_id, "builtin", "view_memory", args
        )

        assert result["success"] is False
        assert result["tool_name"] == "view_memory"
        assert result["error"] == "Tool execution failed"

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_execute_mcp_tool_exception(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test MCP tool execution with exception."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_server.execute_tool.side_effect = Exception("Server error")
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        args = {}
        result = await mcp_tool.execute_mcp_tool(
            admin_user_id, "builtin", "view_memory", args
        )

        assert result["success"] is False
        assert "Server error" in result["error"]
        assert result["tool_name"] == "view_memory"

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_add_mcp_server_placeholder(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test add MCP server (placeholder implementation)."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.add_mcp_server(
            admin_user_id, "http://example.com", "test_server"
        )

        assert result["success"] is False
        assert result["error"] == "NOT_IMPLEMENTED"
        assert "External MCP servers are not yet supported" in result["message"]
        assert result["name"] == "test_server"
        assert result["url"] == "http://example.com"

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_remove_mcp_server_builtin(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test removing built-in MCP server (should fail)."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()

        with pytest.raises(ValueError, match="Cannot remove built-in MCP server"):
            await mcp_tool.remove_mcp_server(admin_user_id, "builtin")

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_remove_mcp_server_placeholder(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test remove MCP server (placeholder implementation)."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.remove_mcp_server(admin_user_id, "external_server")

        assert result["success"] is False
        assert result["error"] == "NOT_IMPLEMENTED"
        assert "External MCP servers are not yet supported" in result["message"]
        assert result["server_id"] == "external_server"

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_update_mcp_server_builtin(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test updating built-in MCP server."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.update_mcp_server(admin_user_id, "builtin", False)

        assert result["success"] is True
        assert result["enabled"] is True  # Built-in server always stays enabled
        assert result["previous_enabled"] is True
        assert "Built-in MCP server is always enabled" in result["message"]

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_update_mcp_server_placeholder(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test update MCP server (placeholder implementation)."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = MagicMock()
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.update_mcp_server(
            admin_user_id, "external_server", True
        )

        assert result["success"] is False
        assert result["error"] == "NOT_IMPLEMENTED"
        assert "External MCP servers are not yet supported" in result["message"]
        assert result["server_id"] == "external_server"
        assert result["enabled"] is True

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_get_mcp_server_status_success(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test successful MCP system status retrieval."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_server.get_tools_for_user.return_value = [
            {"name": "tool1"},
            {"name": "tool2"},
            {"name": "tool3"},
        ]
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.get_mcp_server_status(admin_user_id)

        assert result["healthy"] is True
        assert result["total_servers"] == 1
        assert result["active_servers"] == 1
        assert result["total_tools"] == 3
        assert result["enabled_tools"] == 3
        assert len(result["servers"]) == 1
        assert len(result["issues"]) == 0

    @patch("src.core.tools.mcp_tool.AuthService")
    @patch("src.core.tools.mcp_tool.get_mcp_server")
    async def test_get_mcp_server_status_error(
        self, mock_get_server, mock_auth_class, admin_user_id
    ):
        """Test MCP system status retrieval with error."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = True
        mock_auth_class.return_value = mock_auth

        mock_server = AsyncMock()
        mock_server.get_tools_for_user.side_effect = Exception("Test error")
        mock_get_server.return_value = mock_server

        mcp_tool = MCPTool()
        result = await mcp_tool.get_mcp_server_status(admin_user_id)

        assert result["healthy"] is False
        assert result["total_servers"] == 0
        assert result["active_servers"] == 0
        assert result["total_tools"] == 0
        assert len(result["servers"]) == 0
        assert len(result["issues"]) == 1
        assert "Test error" in result["issues"][0]

    @patch("src.core.tools.mcp_tool.AuthService")
    async def test_get_mcp_server_status_non_admin(
        self, mock_auth_class, regular_user_id
    ):
        """Test MCP system status by non-admin user."""
        mock_auth = MagicMock()
        mock_auth.is_admin.return_value = False
        mock_auth_class.return_value = mock_auth

        mcp_tool = MCPTool()

        with pytest.raises(
            PermissionError, match="MCP tool operations require admin privileges"
        ):
            await mcp_tool.get_mcp_server_status(regular_user_id)
