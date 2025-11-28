"""
MCP (Model Context Protocol) command handlers for DCMAIDBot.

This module provides comprehensive MCP command handlers for:
- /mcp - Show MCP overview and available subcommands
- /mcp tools - List all available MCP tools
- /mcp servers - Show MCP server status
- /mcp health - Check MCP system health
- /mcp stats - Show MCP usage statistics
- /add_mcp <command> <name> <description> - Add new MCP server (admin)
- /remove_mcp <id> - Remove MCP server (admin)
- /update_mcp <id> <enable/disable> - Enable/disable server (admin)
"""

import logging
import os
from typing import Union

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from src.core.tools.mcp_tool import get_mcp_tool
from src.core.types.mcp_types import MCPCategory

logger = logging.getLogger(__name__)

router = Router()

# Get admin IDs from environment with legacy support
# Support for new TG_ADMIN_IDS with fallback to ADMIN_IDS
admin_ids_env = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS", "")
ADMIN_IDS = {int(id.strip()) for id in admin_ids_env.split(",") if id.strip()}


def is_admin(user_id: int) -> bool:
    """Check if user is an admin.

    Args:
        user_id: User ID to check

    Returns:
        True if user is admin
    """
    return user_id in ADMIN_IDS


def format_tool_info(
    tool_name: str, description: str, server_name: str, category: MCPCategory
) -> str:
    """Format tool information for display.

    Args:
        tool_name: Name of the tool
        description: Tool description
        server_name: Name of the server providing the tool
        category: Tool category

    Returns:
        Formatted tool information string
    """
    category_icons = {
        MCPCategory.CONTEXT: "🔍",
        MCPCategory.AUTOMATION: "⚡",
        MCPCategory.SEARCH: "🔎",
        MCPCategory.FILE_SYSTEM: "📁",
        MCPCategory.COMMUNICATION: "💬",
        MCPCategory.ANALYSIS: "📊",
        MCPCategory.OTHER: "🔧",
    }

    icon = category_icons.get(category, "🔧")
    return (
        f"{icon} <b>{tool_name}</b>\n   📝 {description}\n   🖥️ Server: {server_name}\n"
    )


def format_server_info(
    name: str, status: str, description: str, error_message: Union[str, None] = None
) -> str:
    """Format server information for display.

    Args:
        name: Server name
        status: Server status
        description: Server description
        error_message: Optional error message

    Returns:
        Formatted server information string
    """
    status_icons = {
        "active": "🟢",
        "inactive": "⭕",
        "error": "🔴",
        "starting": "🟡",
        "stopping": "🟠",
    }

    icon = status_icons.get(status, "❓")
    result = (
        f"{icon} <b>{name}</b>\n   📝 {description}\n   📊 Status: {status.title()}\n"
    )

    if error_message:
        result += f"   ❌ Error: {error_message}\n"

    return result


@router.message(Command("mcp"))
async def cmd_mcp_overview(message: Message) -> None:
    """Show MCP overview and available subcommands."""
    try:
        mcp_manager = get_mcp_tool()

        # Get basic statistics
        servers = await mcp_manager.list_servers()
        tools = await mcp_manager.list_tools()
        active_servers = len([s for s in servers if s.status.value == "active"])
        enabled_tools = len([t for t in tools if t.status.value == "enabled"])

        overview_text = (
            f"🔧 <b>MCP (Model Context Protocol) System</b>\n\n"
            f"📊 <b>System Overview:</b>\n"
            f"   🖥️ Servers: {active_servers}/{len(servers)} active\n"
            f"   🔧 Tools: {enabled_tools}/{len(tools)} enabled\n\n"
            f"🎯 <b>Available Commands:</b>\n"
            f"   /mcp tools - List all available MCP tools\n"
            f"   /mcp servers - Show MCP server status\n"
            f"   /mcp health - Check MCP system health\n"
            f"   /mcp stats - Show MCP usage statistics\n"
        )

        # Add admin commands if user is admin
        if is_admin(message.from_user.id):
            overview_text += (
                "\n🔐 <b>Admin Commands:</b>\n"
                "   /add_mcp <command> <name> <description> - Add new MCP server\n"
                "   /remove_mcp <name> - Remove MCP server\n"
                "   /update_mcp <name> <enable/disable> - Enable/disable server\n"
            )

        overview_text += "\n💡 <b>Tip:</b> Use /mcp tools to see all available tools and their functionality."

        await message.reply(overview_text, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Error in /mcp command: {e}")
        await message.reply(
            f"❌ <b>Error retrieving MCP overview</b>\n\n"
            f"Failed to load MCP system information: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("mcp_tools"))
async def cmd_mcp_tools(message: Message) -> None:
    """List all available MCP tools."""
    try:
        mcp_manager = get_mcp_tool()
        tools = await mcp_manager.list_tools()

        if not tools:
            await message.reply(
                "🔧 <b>MCP Tools</b>\n\n"
                "No MCP tools are currently available. This could be because:\n"
                "• No MCP servers are configured\n"
                "• All MCP servers are disabled\n"
                "• MCP servers are experiencing errors\n\n"
                "Use /mcp servers to check server status.",
                parse_mode="HTML",
            )
            return

        # Group tools by category
        tools_by_category = {}
        for tool in tools:
            category = tool.category
            if category not in tools_by_category:
                tools_by_category[category] = []
            tools_by_category[category].append(tool)

        response_text = f"🔧 <b>Available MCP Tools ({len(tools)} total)</b>\n\n"

        # Display tools by category
        for category in sorted(tools_by_category.keys(), key=lambda c: c.value):
            category_tools = tools_by_category[category]
            category_names = {
                MCPCategory.CONTEXT: "Context Analysis",
                MCPCategory.AUTOMATION: "Automation",
                MCPCategory.SEARCH: "Search",
                MCPCategory.FILE_SYSTEM: "File System",
                MCPCategory.COMMUNICATION: "Communication",
                MCPCategory.ANALYSIS: "Analysis",
                MCPCategory.OTHER: "Other",
            }

            category_name = category_names.get(category, category.value.title())
            response_text += (
                f"📂 <b>{category_name}</b> ({len(category_tools)} tools)\n"
            )

            for tool in sorted(category_tools, key=lambda t: t.name):
                status_icon = "✅" if tool.status.value == "enabled" else "❌"
                response_text += f"   {status_icon} {format_tool_info(tool.name, tool.description, tool.server_name, tool.category)}"

            response_text += "\n"

        response_text += "💡 <b>Tip:</b> Tools with ❌ are disabled. Use /update_mcp <server> enable to enable them."

        # Split message if too long
        if len(response_text) > 4000:
            parts = [
                response_text[i : i + 4000] for i in range(0, len(response_text), 4000)
            ]
            for part in parts[:-1]:
                await message.reply(part, parse_mode="HTML")
            await message.reply(parts[-1] + "\n\n(continues...)", parse_mode="HTML")
        else:
            await message.reply(response_text, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Error in /mcp_tools command: {e}")
        await message.reply(
            f"❌ <b>Error retrieving MCP tools</b>\n\nFailed to load tools list: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("mcp_servers"))
async def cmd_mcp_servers(message: Message) -> None:
    """Show MCP server status."""
    try:
        mcp_manager = get_mcp_tool()
        servers = await mcp_manager.list_servers()

        if not servers:
            await message.reply(
                "🖥️ <b>MCP Servers</b>\n\n"
                "No MCP servers are configured. Ask an admin to add servers using /add_mcp.",
                parse_mode="HTML",
            )
            return

        response_text = f"🖥️ <b>MCP Servers ({len(servers)} total)</b>\n\n"

        # Count servers by status
        status_counts = {}
        for server in servers:
            status = server.status.value
            status_counts[status] = status_counts.get(status, 0) + 1

        response_text += "📊 <b>Status Summary:</b>\n"
        response_text += f"   🟢 Active: {status_counts.get('active', 0)}\n"
        response_text += f"   ⭕ Inactive: {status_counts.get('inactive', 0)}\n"
        response_text += f"   🔴 Error: {status_counts.get('error', 0)}\n\n"

        # List all servers
        for server in sorted(servers, key=lambda s: s.name):
            enabled_text = "✅ Enabled" if server.config.enabled else "❌ Disabled"
            response_text += format_server_info(
                server.name,
                server.status.value,
                server.config.description,
                server.error_message,
            )
            response_text += f"   ⚙️ {enabled_text}\n"

            # Show tool count for this server
            server_tools = [
                t
                for t in (await mcp_manager.list_tools())
                if t.server_name == server.name
            ]
            enabled_tools = [t for t in server_tools if t.status.value == "enabled"]
            response_text += (
                f"   🔧 Tools: {len(enabled_tools)}/{len(server_tools)} enabled\n\n"
            )

        response_text += (
            "💡 <b>Tip:</b> Use /mcp health for detailed system health check."
        )

        await message.reply(response_text, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Error in /mcp_servers command: {e}")
        await message.reply(
            f"❌ <b>Error retrieving MCP servers</b>\n\n"
            f"Failed to load server list: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("mcp_health"))
async def cmd_mcp_health(message: Message) -> None:
    """Check MCP system health."""
    try:
        mcp_manager = get_mcp_tool()
        health_check = await mcp_manager.get_health_check()

        response_text = "🏥 <b>MCP System Health Check</b>\n\n"

        # Overall health status
        health_emoji = "✅" if health_check.healthy else "⚠️"
        health_status = "Healthy" if health_check.healthy else "Issues Detected"
        response_text += f"{health_emoji} <b>Overall Status:</b> {health_status}\n\n"

        # Detailed statistics
        response_text += "📊 <b>System Statistics:</b>\n"
        response_text += f"   🖥️ Servers: {health_check.active_servers}/{health_check.total_servers} active\n"
        response_text += f"   🔧 Tools: {health_check.enabled_tools}/{health_check.total_tools} enabled\n\n"

        # Health percentages
        if health_check.total_servers > 0:
            server_health_pct = (
                health_check.active_servers / health_check.total_servers
            ) * 100
            response_text += f"📈 <b>Server Health:</b> {server_health_pct:.1f}%\n"

        if health_check.total_tools > 0:
            tool_health_pct = (
                health_check.enabled_tools / health_check.total_tools
            ) * 100
            response_text += f"📈 <b>Tool Health:</b> {tool_health_pct:.1f}%\n\n"

        # Issues if any
        if health_check.issues:
            response_text += "⚠️ <b>Issues Detected:</b>\n"
            for issue in health_check.issues:
                response_text += f"   • {issue}\n"
            response_text += "\n"

            # Suggest actions for admin users
            if is_admin(message.from_user.id):
                response_text += "🔧 <b>Suggested Actions:</b>\n"
                if health_check.active_servers < health_check.total_servers:
                    response_text += "   • Use /update_mcp <server> enable to enable inactive servers\n"
                if health_check.enabled_tools < health_check.total_tools:
                    response_text += "   • Check server logs for tool errors\n"
                response_text += "   • Use /mcp servers for detailed server status\n\n"
        else:
            response_text += "✨ <b>Everything is running smoothly!</b>\n\n"

        response_text += f"🕐 Last check: {health_check.last_check.strftime('%Y-%m-%d %H:%M:%S') if health_check.last_check else 'Unknown'}"

        await message.reply(response_text, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Error in /mcp_health command: {e}")
        await message.reply(
            f"❌ <b>Error performing health check</b>\n\n"
            f"Failed to check system health: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("mcp_stats"))
async def cmd_mcp_stats(message: Message) -> None:
    """Show MCP usage statistics."""
    try:
        mcp_manager = get_mcp_tool()
        stats = await mcp_manager.get_statistics()

        response_text = "📊 <b>MCP Usage Statistics</b>\n\n"

        # Execution statistics
        total_exec = stats.total_executions
        success_exec = stats.successful_executions
        failed_exec = stats.failed_executions

        response_text += "📈 <b>Execution Statistics:</b>\n"
        response_text += f"   🔄 Total executions: {total_exec}\n"
        response_text += f"   ✅ Successful: {success_exec}\n"
        response_text += f"   ❌ Failed: {failed_exec}\n"

        if total_exec > 0:
            success_rate = (success_exec / total_exec) * 100
            response_text += f"   📊 Success rate: {success_rate:.1f}%\n"

        response_text += (
            f"   ⏱️ Average execution time: {stats.average_execution_time_ms:.0f}ms\n\n"
        )

        # Time-based statistics
        response_text += "⏰ <b>Recent Activity:</b>\n"
        response_text += (
            f"   📅 Last 24 hours: {stats.last_24h_executions} executions\n"
        )
        response_text += f"   📅 Last 7 days: {stats.last_7d_executions} executions\n\n"

        # Most used tools
        if stats.most_used_tools:
            response_text += "🏆 <b>Most Used Tools:</b>\n"
            for i, tool_name in enumerate(stats.most_used_tools[:5], 1):
                response_text += f"   {i}. {tool_name}\n"
            response_text += "\n"

        # Category usage
        if stats.category_usage:
            response_text += "📂 <b>Usage by Category:</b>\n"
            sorted_categories = sorted(
                stats.category_usage.items(), key=lambda x: x[1], reverse=True
            )
            for category, count in sorted_categories:
                category_names = {
                    MCPCategory.CONTEXT: "Context Analysis",
                    MCPCategory.AUTOMATION: "Automation",
                    MCPCategory.SEARCH: "Search",
                    MCPCategory.FILE_SYSTEM: "File System",
                    MCPCategory.COMMUNICATION: "Communication",
                    MCPCategory.ANALYSIS: "Analysis",
                    MCPCategory.OTHER: "Other",
                }
                category_name = category_names.get(category, category.value.title())
                response_text += f"   📁 {category_name}: {count} executions\n"
            response_text += "\n"

        # Server usage
        if stats.server_usage:
            response_text += "🖥️ <b>Usage by Server:</b>\n"
            sorted_servers = sorted(
                stats.server_usage.items(), key=lambda x: x[1], reverse=True
            )
            for server_name, count in sorted_servers:
                response_text += f"   🖥️ {server_name}: {count} executions\n"

        await message.reply(response_text, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Error in /mcp_stats command: {e}")
        await message.reply(
            f"❌ <b>Error retrieving statistics</b>\n\n"
            f"Failed to load usage statistics: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("add_mcp"))
async def cmd_add_mcp(message: Message) -> None:
    """Add new MCP server (admin only)."""
    # Check if user is admin
    if not is_admin(message.from_user.id):
        await message.reply(
            "🔒 <b>Access Denied</b>\n\n"
            "This command is only available to administrators.\n\n"
            "<i>If you're an admin, make sure your Telegram ID is in TG_ADMIN_IDS environment variable.</i>",
            parse_mode="HTML",
        )
        return

    # Parse command arguments
    args = message.text.split()
    if len(args) < 4:
        await message.reply(
            "❌ <b>Invalid Command Format</b>\n\n"
            "Usage: /add_mcp <command> <name> <description>\n\n"
            "<b>Example:</b>\n"
            '/add_mcp npx @modelcontextprotocol/server-filesystem /tmp/files "File System Server"\n\n'
            "<b>Parameters:</b>\n"
            "• <command>: Command to start the MCP server\n"
            "• <name>: Server name (unique identifier)\n"
            "• <description>: Server description\n\n"
            "<i>Note: The command should include all necessary arguments and paths.</i>",
            parse_mode="HTML",
        )
        return

    command = args[1]
    name = args[2]
    description = " ".join(args[3:])

    # Validate server name doesn't exist
    try:
        mcp_manager = get_mcp_tool()
        existing_server = await mcp_manager.get_server(name)

        if existing_server:
            await message.reply(
                f"❌ <b>Server Already Exists</b>\n\n"
                f"Server '{name}' already exists.\n\n"
                f"Use /update_mcp {name} enable to enable it, or choose a different name.",
                parse_mode="HTML",
            )
            return

        # For now, we can't actually add servers without modifying the config file
        # This is a limitation of the current implementation
        await message.reply(
            f"⚠️ <b>Feature Not Yet Implemented</b>\n\n"
            f"Adding MCP servers through commands is not yet implemented.\n\n"
            f"To add server '{name}':\n"
            f"1. Edit the .mcp.json configuration file\n"
            f"2. Add the server to the 'mcpServers' section:\n"
            f"```json\n"
            f'"{name}": {{\n'
            f'  "command": "{command}",\n'
            f'  "description": "{description}",\n'
            f'  "enabled": true\n'
            f"}}\n"
            f"```\n"
            f"3. Restart the bot to load the new server\n\n"
            f"<i>This limitation will be addressed in a future update.</i>",
            parse_mode="HTML",
        )

    except Exception as e:
        logger.error(f"Error in /add_mcp command: {e}")
        await message.reply(
            f"❌ <b>Error adding MCP server</b>\n\nFailed to add server: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("remove_mcp"))
async def cmd_remove_mcp(message: Message) -> None:
    """Remove MCP server (admin only)."""
    # Check if user is admin
    if not is_admin(message.from_user.id):
        await message.reply(
            "🔒 <b>Access Denied</b>\n\n"
            "This command is only available to administrators.\n\n"
            "<i>If you're an admin, make sure your Telegram ID is in TG_ADMIN_IDS environment variable.</i>",
            parse_mode="HTML",
        )
        return

    # Parse command arguments
    args = message.text.split()
    if len(args) < 2:
        await message.reply(
            "❌ <b>Invalid Command Format</b>\n\n"
            "Usage: /remove_mcp <server_name>\n\n"
            "<b>Example:</b>\n"
            "/remove_mcp filesystem\n\n"
            "<i>This will permanently remove the server and all its tools.</i>",
            parse_mode="HTML",
        )
        return

    server_name = args[1]

    try:
        mcp_manager = get_mcp_tool()
        existing_server = await mcp_manager.get_server(server_name)

        if not existing_server:
            await message.reply(
                f"❌ <b>Server Not Found</b>\n\n"
                f"Server '{server_name}' does not exist.\n\n"
                f"Use /mcp servers to see all available servers.",
                parse_mode="HTML",
            )
            return

        # For now, we can't actually remove servers without modifying the config file
        # This is a limitation of the current implementation
        await message.reply(
            f"⚠️ <b>Feature Not Yet Implemented</b>\n\n"
            f"Removing MCP servers through commands is not yet implemented.\n\n"
            f"To remove server '{server_name}':\n"
            f"1. Edit the .mcp.json configuration file\n"
            f"2. Remove the server from the 'mcpServers' section\n"
            f"3. Restart the bot to apply changes\n\n"
            f"<i>This limitation will be addressed in a future update.</i>\n\n"
            f"<b>Current server info:</b>\n"
            f"• Description: {existing_server.config.description}\n"
            f"• Status: {existing_server.status.value}\n"
            f"• Enabled: {existing_server.config.enabled}",
            parse_mode="HTML",
        )

    except Exception as e:
        logger.error(f"Error in /remove_mcp command: {e}")
        await message.reply(
            f"❌ <b>Error removing MCP server</b>\n\nFailed to remove server: {e!s}",
            parse_mode="HTML",
        )


@router.message(Command("update_mcp"))
async def cmd_update_mcp(message: Message) -> None:
    """Enable/disable MCP server (admin only)."""
    # Check if user is admin
    if not is_admin(message.from_user.id):
        await message.reply(
            "🔒 <b>Access Denied</b>\n\n"
            "This command is only available to administrators.\n\n"
            "<i>If you're an admin, make sure your Telegram ID is in TG_ADMIN_IDS environment variable.</i>",
            parse_mode="HTML",
        )
        return

    # Parse command arguments
    args = message.text.split()
    if len(args) < 3:
        await message.reply(
            "❌ <b>Invalid Command Format</b>\n\n"
            "Usage: /update_mcp <server_name> <enable|disable>\n\n"
            "<b>Examples:</b>\n"
            "/update_mcp filesystem enable\n"
            "/update_mcp browser disable\n\n"
            "<i>This will enable or disable the specified MCP server and all its tools.</i>",
            parse_mode="HTML",
        )
        return

    server_name = args[1]
    action = args[2].lower()

    if action not in ["enable", "disable"]:
        await message.reply(
            "❌ <b>Invalid Action</b>\n\n"
            "Action must be either 'enable' or 'disable'.\n\n"
            "<b>Examples:</b>\n"
            "/update_mcp filesystem enable\n"
            "/update_mcp browser disable",
            parse_mode="HTML",
        )
        return

    try:
        mcp_manager = get_mcp_tool()
        existing_server = await mcp_manager.get_server(server_name)

        if not existing_server:
            await message.reply(
                f"❌ <b>Server Not Found</b>\n\n"
                f"Server '{server_name}' does not exist.\n\n"
                f"Use /mcp servers to see all available servers.",
                parse_mode="HTML",
            )
            return

        # Perform the action
        if action == "enable":
            result = await mcp_manager.enable_server(server_name)
            if result.success:
                await message.reply(
                    f"✅ <b>Server Enabled Successfully</b>\n\n"
                    f"Server '{server_name}' has been enabled and is now starting.\n\n"
                    f"📊 {result.message}\n\n"
                    f"Use /mcp servers to check the server status.",
                    parse_mode="HTML",
                )
            else:
                await message.reply(
                    f"❌ <b>Failed to Enable Server</b>\n\n"
                    f"Could not enable server '{server_name}':\n\n"
                    f"{result.message}",
                    parse_mode="HTML",
                )

        else:  # disable
            result = await mcp_manager.disable_server(server_name)
            if result.success:
                await message.reply(
                    f"✅ <b>Server Disabled Successfully</b>\n\n"
                    f"Server '{server_name}' has been disabled.\n\n"
                    f"📊 {result.message}\n\n"
                    f"Use /mcp servers to check the server status.",
                    parse_mode="HTML",
                )
            else:
                await message.reply(
                    f"❌ <b>Failed to Disable Server</b>\n\n"
                    f"Could not disable server '{server_name}':\n\n"
                    f"{result.message}",
                    parse_mode="HTML",
                )

    except Exception as e:
        logger.error(f"Error in /update_mcp command: {e}")
        await message.reply(
            f"❌ <b>Error updating MCP server</b>\n\nFailed to update server: {e!s}",
            parse_mode="HTML",
        )
