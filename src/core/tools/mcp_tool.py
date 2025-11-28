"""MCP (Model Context Protocol) Tool for dcmaidbot.

Provides comprehensive MCP server and tool management with proper access control.
Admins can list, add, remove, and manage MCP servers and execute their tools.
"""

import logging
from typing import Union

from src.core.mcp.server import get_mcp_server
from src.core.services.auth_service import AuthService
from src.core.types.shared_types import (
    JSONValue,
    UserID,
)

logger = logging.getLogger(__name__)


class MCPTool:
    """MCP Tool management and execution handler with admin-only access control.

    Provides methods for managing MCP servers and executing their tools.
    All operations require admin privileges for security.
    """

    def __init__(self) -> None:
        """Initialize MCP Tool with auth service and MCP server."""
        self.auth_service = AuthService()
        self.mcp_server = get_mcp_server()
        logger.info("MCPTool initialized")

    def _check_admin_access(self, user_id: UserID) -> None:
        """Check if user has admin access.

        Args:
            user_id: User ID to check

        Raises:
            PermissionError: If user is not admin
        """
        if not self.auth_service.is_admin(user_id):
            raise PermissionError("MCP tool operations require admin privileges")

    async def list_mcp_servers(self, user_id: UserID) -> list[dict[str, JSONValue]]:
        """List all available MCP servers.

        Args:
            user_id: User ID making the request

        Returns:
            List of MCP server information dictionaries

        Raises:
            PermissionError: If user is not admin
        """
        self._check_admin_access(user_id)

        logger.info(f"Admin user {user_id} listing MCP servers")

        try:
            # Get tools from MCP server to extract server information
            tools = self.mcp_server.get_tools_for_user(user_id)

            # Extract unique server information from tools
            servers = {}
            for _tool in tools:
                # For now, we have one built-in MCP server
                # In future, this would iterate through multiple configured servers
                server_name = "builtin"
                if server_name not in servers:
                    servers[server_name] = {
                        "id": server_name,
                        "name": "Built-in MCP Server",
                        "description": "Built-in MCP server for admin memory and lesson management",
                        "status": "active",
                        "tool_count": 0,
                        "enabled": True,
                        "url": "builtin://local",
                        "category": "admin",
                    }
                servers[server_name]["tool_count"] += 1

            server_list = list(servers.values())
            logger.info(f"Found {len(server_list)} MCP servers for user {user_id}")

            return server_list

        except Exception as e:
            logger.error(f"Error listing MCP servers for user {user_id}: {e}")
            raise RuntimeError(f"Failed to list MCP servers: {e!s}")

    async def get_mcp_tools(
        self, user_id: UserID, server_id: str
    ) -> dict[str, JSONValue]:
        """Get all tools available from a specific MCP server.

        Args:
            user_id: User ID making the request
            server_id: MCP server ID

        Returns:
            Dictionary containing server tools information

        Raises:
            PermissionError: If user is not admin
            ValueError: If server_id is invalid
        """
        self._check_admin_access(user_id)

        if server_id != "builtin":
            raise ValueError(f"Unknown server_id: {server_id}")

        logger.info(f"Admin user {user_id} getting tools from MCP server {server_id}")

        try:
            # Get tools from MCP server
            tools = self.mcp_server.get_tools_for_user(user_id)

            # Format tools for response
            formatted_tools = [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool.get("parameters", {}),
                    "admin_only": tool.get("admin_only", False),
                    "enabled": True,
                    "category": "admin" if tool.get("admin_only", False) else "general",
                }
                for tool in tools
            ]

            result = {
                "server_id": server_id,
                "server_name": "Built-in MCP Server",
                "tools": formatted_tools,
                "tool_count": len(formatted_tools),
                "status": "active",
            }

            logger.info(f"Found {len(formatted_tools)} tools on server {server_id}")
            return result

        except Exception as e:
            logger.error(f"Error getting tools from server {server_id}: {e}")
            raise RuntimeError(f"Failed to get MCP tools: {e!s}")

    async def execute_mcp_tool(
        self,
        user_id: UserID,
        server_id: str,
        tool_name: str,
        args: dict[str, JSONValue],
    ) -> dict[str, JSONValue]:
        """Execute a tool on an MCP server.

        Args:
            user_id: User ID making the request
            server_id: MCP server ID
            tool_name: Name of tool to execute
            args: Tool arguments

        Returns:
            Dictionary containing tool execution result

        Raises:
            PermissionError: If user is not admin
            ValueError: If server_id or tool_name is invalid
        """
        self._check_admin_access(user_id)

        if server_id != "builtin":
            raise ValueError(f"Unknown server_id: {server_id}")

        logger.info(
            f"Admin user {user_id} executing tool {tool_name} on server {server_id}"
        )

        try:
            # Execute tool through MCP server
            result = await self.mcp_server.execute_tool(
                tool_name=tool_name,
                arguments=args,
                user_id=user_id,
            )

            # Format execution result
            execution_result = {
                "success": result.get("success", False),
                "data": result.get("data"),
                "message": result.get("message", ""),
                "error": result.get("error"),
                "tool_name": tool_name,
                "server_id": server_id,
                "execution_time": 0,  # Not tracked by current MCP server
                "timestamp": None,  # Not tracked by current MCP server
            }

            if result.get("success"):
                logger.info(f"Tool {tool_name} executed successfully")
            else:
                logger.warning(
                    f"Tool {tool_name} execution failed: {result.get('error')}"
                )

            return execution_result

        except Exception as e:
            logger.error(f"Error executing tool {tool_name}: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": f"Failed to execute tool {tool_name}",
                "tool_name": tool_name,
                "server_id": server_id,
                "execution_time": 0,
                "timestamp": None,
            }

    async def add_mcp_server(
        self, user_id: UserID, url: str, name: str
    ) -> dict[str, JSONValue]:
        """Add a new MCP server (placeholder for future implementation).

        Args:
            user_id: User ID making the request
            url: MCP server URL
            name: Server name

        Returns:
            Dictionary containing operation result

        Raises:
            PermissionError: If user is not admin
            NotImplementedError: As external MCP servers not yet supported
        """
        self._check_admin_access(user_id)

        logger.info(
            f"Admin user {user_id} attempting to add MCP server {name} at {url}"
        )

        # For now, we only support the built-in MCP server
        # This is a placeholder for future implementation
        result = {
            "success": False,
            "message": "External MCP servers are not yet supported",
            "error": "NOT_IMPLEMENTED",
            "server_id": None,
            "name": name,
            "url": url,
        }

        logger.warning(f"Add MCP server request rejected: {result['message']}")
        return result

    async def remove_mcp_server(
        self, user_id: UserID, server_id: str
    ) -> dict[str, JSONValue]:
        """Remove an MCP server (placeholder for future implementation).

        Args:
            user_id: User ID making the request
            server_id: MCP server ID to remove

        Returns:
            Dictionary containing operation result

        Raises:
            PermissionError: If user is not admin
            ValueError: If trying to remove built-in server
            NotImplementedError: As external MCP servers not yet supported
        """
        self._check_admin_access(user_id)

        logger.info(f"Admin user {user_id} attempting to remove MCP server {server_id}")

        if server_id == "builtin":
            raise ValueError("Cannot remove built-in MCP server")

        # For now, we only support the built-in MCP server
        # This is a placeholder for future implementation
        result = {
            "success": False,
            "message": "External MCP servers are not yet supported",
            "error": "NOT_IMPLEMENTED",
            "server_id": server_id,
        }

        logger.warning(f"Remove MCP server request rejected: {result['message']}")
        return result

    async def update_mcp_server(
        self, user_id: UserID, server_id: str, enabled: bool
    ) -> dict[str, JSONValue]:
        """Update MCP server status (placeholder for future implementation).

        Args:
            user_id: User ID making the request
            server_id: MCP server ID to update
            enabled: New enabled status

        Returns:
            Dictionary containing operation result

        Raises:
            PermissionError: If user is not admin
            NotImplementedError: As external MCP servers not yet supported
        """
        self._check_admin_access(user_id)

        logger.info(
            f"Admin user {user_id} attempting to update MCP server {server_id} "
            f"enabled={enabled}"
        )

        if server_id == "builtin":
            # For built-in server, we can return a successful response
            # though we don't actually change anything
            result = {
                "success": True,
                "message": "Built-in MCP server is always enabled",
                "server_id": server_id,
                "enabled": True,
                "previous_enabled": True,
            }

            logger.info("Built-in MCP server status update requested, no change needed")
            return result

        # For external servers, this is a placeholder for future implementation
        result = {
            "success": False,
            "message": "External MCP servers are not yet supported",
            "error": "NOT_IMPLEMENTED",
            "server_id": server_id,
            "enabled": enabled,
        }

        logger.warning(f"Update MCP server request rejected: {result['message']}")
        return result

    async def get_mcp_server_status(self, user_id: UserID) -> dict[str, JSONValue]:
        """Get overall MCP system status.

        Args:
            user_id: User ID making the request

        Returns:
            Dictionary containing MCP system status

        Raises:
            PermissionError: If user is not admin
        """
        self._check_admin_access(user_id)

        logger.info(f"Admin user {user_id} requesting MCP system status")

        try:
            servers = await self.list_mcp_servers(user_id)
            total_tools = 0

            for server in servers:
                total_tools += server.get("tool_count", 0)

            status = {
                "healthy": True,
                "total_servers": len(servers),
                "active_servers": len(
                    [s for s in servers if s.get("status") == "active"]
                ),
                "total_tools": total_tools,
                "enabled_tools": total_tools,  # All tools are enabled in current implementation
                "servers": servers,
                "last_check": None,  # Could add timestamp tracking
                "issues": [],  # Could add health check issues
            }

            logger.info(
                f"MCP system status: {status['total_servers']} servers, {status['total_tools']} tools"
            )
            return status

        except Exception as e:
            logger.error(f"Error getting MCP system status: {e}")
            return {
                "healthy": False,
                "total_servers": 0,
                "active_servers": 0,
                "total_tools": 0,
                "enabled_tools": 0,
                "servers": [],
                "last_check": None,
                "issues": [f"Error getting status: {e!s}"],
            }


# Singleton instance for consistent access
_mcp_tool_instance: Union[MCPTool, None] = None


def get_mcp_tool() -> MCPTool:
    """Get the MCP tool singleton instance.

    Returns:
        MCPTool instance
    """
    global _mcp_tool_instance
    if _mcp_tool_instance is None:
        _mcp_tool_instance = MCPTool()
    return _mcp_tool_instance
