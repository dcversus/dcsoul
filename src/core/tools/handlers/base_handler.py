"""Base class for tool handlers.

Provides common functionality and interface for all tool handlers.
"""

import logging
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.types.executor_types import (
    ExecutorResult,
    ToolArguments,
)

logger = logging.getLogger(__name__)


class BaseHandler(ABC):
    """Base class for all tool handlers.

    Each handler should inherit from this class and implement
    the execute_tool method for their specific tools.
    """

    def __init__(self, session: "AsyncSession"):
        """Initialize handler with database session.

        Args:
            session: SQLAlchemy async session
        """
        self.session = session

    @abstractmethod
    async def execute_tool(
        self,
        tool_name: str,
        arguments: ToolArguments,
        user_id: int,
        chat_id: Optional[int] = None,
        platform: Optional[str] = None,
    ) -> ExecutorResult:
        """Execute a specific tool.

        Args:
            tool_name: Name of the tool to execute
            arguments: Tool arguments
            user_id: ID of the user executing the tool
            chat_id: ID of the chat (if applicable)
            platform: Platform name (telegram, discord, etc.)

        Returns:
            Result of tool execution
        """

    @staticmethod
    def success_result(**fields) -> ExecutorResult:
        """Create a successful result.

        Args:
            **fields: Result fields

        Returns:
            Success result dictionary
        """
        return {
            "success": True,
            **fields,
        }

    @staticmethod
    def error_result(
        error_message: str, vague_message: Optional[str] = None
    ) -> ExecutorResult:
        """Create an error result.

        Args:
            error_message: Detailed error message
            vague_message: User-friendly error message

        Returns:
            Error result dictionary
        """
        return {
            "success": False,
            "error": error_message,
            "message": vague_message or "An error occurred while executing the tool",
        }
