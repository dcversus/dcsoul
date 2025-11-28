"""Access control utilities for tool execution.

This module handles permission checking for tool execution
based on user roles and authentication status.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.services.auth_service import AuthService


def check_tool_permission(
    tool_name: str,
    user_id: int,
    auth_service: "AuthService",
    is_admin: bool = False,
) -> bool:
    """Check if a user has permission to execute a tool.

    Args:
        tool_name: Name of the tool being executed
        user_id: ID of the user attempting execution
        auth_service: Authentication service instance
        is_admin: Whether the user is an admin

    Returns:
        True if user has permission, False otherwise
    """
    # Admin tools require admin status
    admin_tools = {
        "create_lesson",
        "edit_lesson",
        "delete_lesson",
        "create_nudge_token",
        "list_nudge_tokens",
        "deactivate_nudge_token",
        "get_nudge_token_info",
        "game_master_action",
        "edit_message",
    }

    if tool_name in admin_tools and not is_admin:
        return False

    # Additional permission checks can be added here
    # e.g., friend-based access, subscription tiers, etc.

    return auth_service.is_authenticated(user_id)


def require_admin(user_id: int, auth_service: "AuthService") -> bool:
    """Check if user is an admin.

    Args:
        user_id: ID of the user
        auth_service: Authentication service

    Returns:
        True if user is admin, False otherwise
    """
    return auth_service.is_admin(user_id)


def require_auth(user_id: int, auth_service: "AuthService") -> bool:
    """Check if user is authenticated.

    Args:
        user_id: ID of the user
        auth_service: Authentication service

    Returns:
        True if user is authenticated, False otherwise
    """
    return auth_service.is_authenticated(user_id)
