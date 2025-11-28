"""Type definitions for MCP (Model Context Protocol) functionality."""

from enum import Enum
from typing import Optional, TypedDict


class MCPCategory(Enum):
    """MCP tool category enumeration."""

    CONTEXT = "context"
    AUTOMATION = "automation"
    SEARCH = "search"
    FILE_SYSTEM = "file_system"
    COMMUNICATION = "communication"
    ANALYSIS = "analysis"
    OTHER = "other"


class MCPServerStatus(Enum):
    """MCP server status enumeration."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    ERROR = "error"
    STARTING = "starting"
    STOPPING = "stopping"


class MCPToolStatus(Enum):
    """MCP tool status enumeration."""

    ENABLED = "enabled"
    DISABLED = "disabled"
    ERROR = "error"


class MCPServerConfig(TypedDict, total=False):
    """MCP server configuration."""

    name: str
    command: str
    args: list[str]
    description: str
    enabled: bool
    env: Optional[dict[str, str]]


class MCPServer(TypedDict):
    """MCP server representation."""

    name: str
    config: MCPServerConfig
    status: MCPServerStatus


class MCPTool(TypedDict, total=False):
    """MCP tool representation."""

    name: str
    description: str
    server_name: str
    parameters: list
    status: MCPToolStatus
    category: MCPCategory


class MCPHealthCheck(TypedDict, total=False):
    """MCP health check result."""

    healthy: bool
    total_servers: int
    active_servers: int
    total_tools: int
    enabled_tools: int
    last_check: str
    issues: Optional[list[str]]


class MCPStatistics(TypedDict, total=False):
    """MCP usage statistics."""

    total_executions: int
    successful_executions: int
    failed_executions: int
    average_execution_time_ms: float
    most_used_tools: list[str]
    category_usage: dict[MCPCategory, int]
    server_usage: dict[str, int]
    last_24h_executions: int
    last_7d_executions: int
