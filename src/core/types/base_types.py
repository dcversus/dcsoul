"""
Base Types Module - Common Type Definitions for DC MaidBot

This module contains foundational type definitions used across the entire codebase.
Consolidates common patterns, eliminates duplication, and provides standardized types.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional, TypedDict, Union

# ============================================================================
# CORE JSON TYPES - Consolidated definition used across all modules
# ============================================================================

JSONValue = Union[str, int, float, bool, list["JSONValue"], dict[str, "JSONValue"]]
JSONObject = dict[str, JSONValue]
JSONArray = list[JSONValue]

# ============================================================================
# BASE ENTITY TYPES - Common patterns for database entities
# ============================================================================


class BaseEntity(TypedDict, total=False):
    """Base entity with common fields for database models."""

    id: int
    created_at: datetime | str | float
    updated_at: datetime | str | float | None


class TimestampedEntity(BaseEntity, total=True):
    """Entity with required timestamp fields."""


class UserScopedEntity(BaseEntity):
    """Entity that belongs to a user."""

    user_id: int
    chat_id: int | None


class ChatScopedEntity(BaseEntity):
    """Entity that belongs to a chat."""

    chat_id: int


# ============================================================================
# COMMON IDENTIFIER TYPES
# ============================================================================

# Basic ID types
UserID = int
ChatID = int
MessageID = int
GuildID = int
ChannelID = int
RoleID = int

# String-based IDs
SessionID = str
TokenID = str
RequestID = str
EventID = str
UUID = str

# ============================================================================
# TIMESTAMP AND TIME TYPES
# ============================================================================

TimestampStr = str
TimestampFloat = float
TimestampUnix = int
ISODateTime = str

# ============================================================================
# COMMON RESPONSE PATTERNS
# ============================================================================


class BaseResponse(TypedDict, total=False):
    """Base response structure with common fields."""

    success: bool
    message: str
    error: str | None
    timestamp: datetime | str | float


class DataResponse(TypedDict, total=False):
    """Response structure containing data payload."""

    success: bool
    data: JSONValue | list[JSONValue] | None
    message: str | None
    error: str | None


class PaginatedResponse(TypedDict, total=False):
    """Response structure with pagination information."""

    success: bool
    data: JSONValue | list[JSONValue]
    pagination: dict[str, int | str | bool]
    message: str | None


class ErrorResponse(TypedDict, total=False):
    """Standardized error response structure."""

    success: Literal[False]
    error: str
    error_code: str | None
    error_type: str | None
    details: dict[str, JSONValue] | None
    timestamp: datetime | str | float | None
    request_id: str | None


# ============================================================================
# STATUS AND HEALTH TYPES
# ============================================================================


class ComponentStatus(TypedDict, total=False):
    """Status information for a system component."""

    status: Literal["healthy", "unhealthy", "degraded", "unknown"]
    response_time: float | None
    last_update: datetime | str | float | None
    error: str | None
    details: dict[str, JSONValue] | None


class SystemHealth(TypedDict, total=False):
    """Overall system health status."""

    status: Literal["healthy", "unhealthy", "degraded"]
    components: dict[str, ComponentStatus]
    last_check: datetime | str | float
    uptime: float | None


# ============================================================================
# CONFIGURATION TYPES
# ============================================================================


class RateLimitConfig(TypedDict, total=False):
    """Rate limiting configuration."""

    max_requests_per_minute: int
    window_seconds: int
    skip_users: list[UserID]
    burst_limit: int | None


class DatabaseConfig(TypedDict, total=False):
    """Database connection configuration."""

    url: str
    pool_size: int
    max_overflow: int
    pool_timeout: int
    echo: bool


class APIConfig(TypedDict, total=False):
    """API configuration."""

    base_url: str
    timeout: int
    retry_attempts: int
    headers: dict[str, str]
    auth_token: str | None


# ============================================================================
# METRICS AND STATISTICS TYPES
# ============================================================================


class BasicMetrics(TypedDict, total=False):
    """Basic performance metrics."""

    total_operations: int
    successful_operations: int
    failed_operations: int
    average_response_time: float
    success_rate: float
    last_updated: datetime | str | float


class TokenUsageMetrics(TypedDict, total=False):
    """Token usage statistics."""

    tokens_used: int
    tokens_total: int
    average_tokens_per_request: float
    requests_count: int
    cost_estimate: float | None


class PerformanceMetrics(TypedDict, total=False):
    """Detailed performance metrics."""

    cpu_usage: float | None
    memory_usage: float | None
    response_time_p50: float
    response_time_p95: float
    response_time_p99: float
    throughput: float
    error_rate: float


# ============================================================================
# EVENT AND LOGGING TYPES
# ============================================================================


class BaseEvent(TypedDict, total=False):
    """Base event structure for logging and analytics."""

    event_type: str
    timestamp: datetime | str | float
    user_id: UserID | None
    chat_id: ChatID | None
    session_id: SessionID | None
    data: dict[str, JSONValue]


class ErrorEvent(TypedDict, total=False):
    """Event structure for error logging."""

    event_type: Literal["error"]
    timestamp: datetime | str | float
    user_id: UserID | None
    chat_id: ChatID | None
    session_id: SessionID | None
    data: dict[str, JSONValue]
    error: str
    error_type: str
    stack_trace: str | None
    context: dict[str, JSONValue] | None


class UserActionEvent(TypedDict, total=False):
    """Event structure for user actions."""

    event_type: Literal["user_action"]
    timestamp: datetime | str | float
    user_id: UserID | None
    chat_id: ChatID | None
    session_id: SessionID | None
    data: dict[str, JSONValue]
    action: str
    parameters: dict[str, JSONValue] | None
    result: Literal["success", "failure", "pending"] | None


# ============================================================================
# VALIDATION TYPES
# ============================================================================


class ValidationResult(TypedDict, total=False):
    """Validation result structure."""

    is_valid: bool
    errors: list[str]
    warnings: list[str]
    details: dict[str, JSONValue] | None


class FieldValidation(TypedDict, total=False):
    """Individual field validation result."""

    field: str
    is_valid: bool
    error_message: str | None
    expected_type: str | None
    actual_value: JSONValue | None


# ============================================================================
# UTILITY TYPE ALIASES
# ============================================================================

# Common union types for flexible data handling
FlexibleString = Union[str, None]
FlexibleNumber = Union[int, float, None]
FlexibleBool = Union[bool, None]
FlexibleTimestamp = Union[datetime, str, float, None]

# Database field types
OptionalJSONField = Optional[JSONObject]
RequiredJSONField = JSONObject

# Common coordinate/position types
Position2D = tuple[float, float]
Position3D = tuple[float, float, float]

# Dynamic value types for flexible data handling
DynamicValue = Union[
    str, int, float, bool, list["DynamicValue"], dict[str, "DynamicValue"], None
]

# ============================================================================
# EXPORTS
# ============================================================================

__all__ = [
    "UUID",
    "APIConfig",
    # Base entity types
    "BaseEntity",
    # Event types
    "BaseEvent",
    # Response types
    "BaseResponse",
    # Metrics types
    "BasicMetrics",
    "ChannelID",
    "ChatID",
    "ChatScopedEntity",
    # Status types
    "ComponentStatus",
    "DataResponse",
    "DatabaseConfig",
    "DynamicValue",
    "ErrorEvent",
    "ErrorResponse",
    "EventID",
    "FieldValidation",
    "FlexibleBool",
    "FlexibleNumber",
    # Utility aliases
    "FlexibleString",
    "FlexibleTimestamp",
    "GuildID",
    "ISODateTime",
    "JSONArray",
    "JSONObject",
    # Core JSON types
    "JSONValue",
    "MessageID",
    "OptionalJSONField",
    "PaginatedResponse",
    "PerformanceMetrics",
    "Position2D",
    "Position3D",
    # Configuration types
    "RateLimitConfig",
    "RequestID",
    "RequiredJSONField",
    "RoleID",
    "SessionID",
    "SystemHealth",
    "TimestampFloat",
    # Timestamp types
    "TimestampStr",
    "TimestampUnix",
    "TimestampedEntity",
    "TokenID",
    "TokenUsageMetrics",
    "UserActionEvent",
    # ID types
    "UserID",
    "UserScopedEntity",
    # Validation types
    "ValidationResult",
]
