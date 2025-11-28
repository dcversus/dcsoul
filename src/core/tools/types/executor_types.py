"""Shared types for tool executor.

This module contains common types used across all tool handlers
to avoid circular imports and provide type safety.
"""

from typing import TYPE_CHECKING, Union

from src.core.types.shared_types import JSONValue

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.services.auth_service import AuthService
    from src.core.services.llm_service import LLMService
    from src.core.services.tool_service import ToolService

    # Context passed to all handlers
    class ExecutionContext:
        session: AsyncSession
        auth_service: AuthService
        llm_service: LLMService
        tool_service: ToolService


# Tool executor specific types
ToolArgValue = Union[str, int, float, bool, None, list[str], dict[str, JSONValue]]
ToolArguments = dict[str, ToolArgValue]
ExecutorResult = dict[str, ToolArgValue]
