"""Protocol interfaces for tool execution with strict typing.

This module defines typed boundaries around dynamic tool execution areas,
providing maximum type safety while maintaining flexibility."""

from typing import Optional, Protocol, TypeVar, Union, runtime_checkable

from src.core.types.shared_types import JSONValue

# Type variables for generic tool operations
R = TypeVar("R", covariant=True)  # Return type

# Define specific, bounded types instead of JSONValue
PrimitiveValue = Union[str, int, float, list[dict[str, str]], bool, None]
StructuredValue = Union[PrimitiveValue, list[PrimitiveValue], dict[str, PrimitiveValue]]
ToolArguments = dict[str, StructuredValue]
ToolResult = dict[str, StructuredValue]

# Strict typing for OpenAI function schemas with specific structure
ParameterSchema = dict[str, str]  # Simplified for Python 3.9 compatibility
ParameterProperties = Union[
    dict[str, dict[str, bool]], list[str], str, list[dict[str, str]], bool
]
OpenAIFunctionSchema = dict[str, str]
OpenAIToolParameters = Union[
    dict[str, str],  # Simplified type["object"]
    ParameterProperties,
]
ToolSchema = Union[
    dict[str, str],  # Simplified type["function"]
    dict[
        str,
        dict[str, Union[str, dict[str, JSONValue]]],
    ],
]


# Simplified tool function type that can be used without parameters
@runtime_checkable
class SimpleToolFunction(Protocol):
    """Simplified protocol for tool functions with basic typing."""

    async def __call__(self, **kwargs: StructuredValue) -> ToolResult:
        """Execute the tool function with given arguments."""
        ...


@runtime_checkable
class ToolRegistryProtocol(Protocol):
    """Protocol for tool registry with strict typing."""

    def get_tool_names(self) -> list[str]:
        """Get names of all registered tools."""
        ...

    def get_tool_schemas(self) -> list[ToolSchema]:
        """Get all tool schemas for OpenAI API."""
        ...

    async def call_tool(self, name: str, arguments: ToolArguments) -> ToolResult:
        """Call a registered tool by name with typed arguments."""
        ...


@runtime_checkable
class ToolExecutorProtocol(Protocol):
    """Protocol for tool executor with strict typing."""

    async def execute(
        self,
        tool_name: str,
        arguments: ToolArguments,
        user_id: int,
        message_text: Optional[str] = None,
        chat_id: Optional[int] = None,
    ) -> ToolResult:
        """Execute a tool and return typed result."""
        ...


@runtime_checkable
class AuthenticatedToolExecutor(ToolExecutorProtocol, Protocol):
    """Protocol for tool executor with authentication support."""

    async def execute(
        self,
        tool_name: str,
        arguments: ToolArguments,
        user_id: int,
        message_text: Optional[str] = None,
        chat_id: Optional[int] = None,
    ) -> ToolResult:
        """Execute a tool with authentication and authorization."""
        ...


@runtime_checkable
class ToolValidator(Protocol):
    """Protocol for tool validation with strict typing."""

    def validate_tool_name(self, tool_name: str) -> Union[str, list, bool]:
        """Validate if a tool name is allowed."""
        ...

    def validate_arguments(
        self, tool_name: str, arguments: ToolArguments
    ) -> Union[str, list, bool]:
        """Validate tool arguments against schema."""
        ...


@runtime_checkable
class ToolLogger(Protocol):
    """Protocol for tool execution logging with strict typing."""

    def log_execution(
        self,
        tool_name: str,
        user_id: int,
        arguments: ToolArguments,
        result: ToolResult,
        execution_time_ms: Optional[float] = None,
    ) -> None:
        """Log tool execution with typed parameters."""
        ...

    def log_error(
        self,
        tool_name: str,
        user_id: int,
        arguments: ToolArguments,
        error: Exception,
        execution_time_ms: Optional[float] = None,
    ) -> None:
        """Log tool execution error with typed parameters."""
        ...


# Type aliases for common patterns with strict typing
# Note: Protocol[P] removed as ParamSpec is not available in Python 3.9
# ToolMiddleware will be defined later when needed


# Strict result types for better type safety
class ToolExecutionResult:
    """Typed result for tool execution."""

    def __init__(
        self,
        success: Union[str, list, bool],
        data: Optional[ToolArguments] = None,
        error: Optional[str] = None,
        execution_time_ms: Optional[float] = None,
    ) -> None:
        self.success = success
        self.data = data or {}
        self.error = error
        self.execution_time_ms = execution_time_ms

    def to_dict(self) -> ToolResult:
        """Convert to dictionary format."""
        result: ToolResult = {"success": self.success}
        if self.data:
            result.update(self.data)
        if self.error:
            result["error"] = self.error
        if self.execution_time_ms is not None:
            result["execution_time_ms"] = self.execution_time_ms
        return result


class ToolRegistration:
    """Typed tool registration metadata."""

    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict[str, JSONValue],
        function: SimpleToolFunction,
        access_level: str = "public",  # Simplified for Python 3.9 compatibility
        enabled: Union[str, list, bool] = True,
    ) -> None:
        self.name = name
        self.description = description
        self.parameters = parameters
        self.function = function
        self.access_level = access_level
        self.enabled = enabled

    def to_openai_schema(self) -> dict[str, JSONValue]:
        """Convert to OpenAI function calling schema."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


# Type guards for runtime type checking with strict typing
def is_tool_arguments(value: object) -> Union[str, list, bool]:
    """Type guard for ToolArguments."""
    return isinstance(value, dict) and all(isinstance(k, str) for k in value)


def is_tool_result(value: object) -> Union[str, list, bool]:
    """Type guard for ToolResult."""
    return (
        isinstance(value, dict)
        and "success" in value
        and isinstance(value["success"], (str, list, bool))
    )
