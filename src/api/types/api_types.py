"""
API Type Definitions for DCMAIDBot

Provides TypedDict types for all API requests and responses to ensure
complete type safety and eliminate Any types in the API layer.
"""

from typing import Literal, TypedDict, Union

from src.core.types.shared_types import JSONValue

# Import JSONValue from common types


# Base API response types
class BaseAPIResponse(TypedDict, total=False):
    """Base response type for all API endpoints."""

    message: str
    timestamp: str


class ErrorResponse(BaseAPIResponse):
    """Error response type."""

    success: Literal[False]
    error: str
    code: str


class SuccessResponse(BaseAPIResponse):
    """Success response type."""

    success: Literal[True]
    data: dict[str, JSONValue]


# /call endpoint types
class CallUserInfo(TypedDict):
    """User information in call request."""

    username: str
    first_name: str
    last_name: str


class CallRequest(TypedDict):
    """Request payload for /call endpoint."""

    user_id: int
    message: str
    command: str
    is_admin: bool
    room_id: str
    chat_id: int
    user: CallUserInfo


class CallResponse(SuccessResponse):
    """Response from /call endpoint."""

    response: str
    command_handled: str
    tools_used: list[str]
    room_id: str


# /status endpoint types
class SystemStatus(TypedDict):
    """System status information."""

    status: str
    uptime: str
    memory_usage: str
    database_connected: Union[str, list[dict[str, str]], bool]
    last_command: str


class HealthStatus(TypedDict):
    """Health check status."""

    healthy: Union[str, list[dict[str, str]], bool]
    checks: dict[str, Union[str, list[dict[str, str]], bool]]
    timestamp: str


class StatusResponse(SuccessResponse):
    """Response from /status endpoint."""

    system: SystemStatus
    database: dict[str, JSONValue]
    llm: dict[str, JSONValue]
    thoughts: list[dict[str, JSONValue]]


# /nudge endpoint types
class NudgeRequest(TypedDict):
    """Request payload for /nudge endpoint."""

    user_id: int
    message: str
    context: dict[str, JSONValue]
    priority: str  # "low", "medium", "high"


class NudgeResponse(SuccessResponse):
    """Response from /nudge endpoint."""

    nudged: bool
    nudge_id: str
    nudge_message: str


# /friends endpoint types
class FriendInfo(TypedDict):
    """Friend information."""

    user_id: int
    username: str
    first_name: str
    added_at: str
    status: str  # "active", "pending", "blocked"


class FriendsListResponse(SuccessResponse):
    """Response from friends list endpoint."""

    friends: list[FriendInfo]
    total: int
    pending_requests: list[FriendInfo]


class FriendRequest(TypedDict):
    """Friend request data."""

    user_id: int
    message: str


class FriendRequestResponse(SuccessResponse):
    """Response to friend request operations."""

    request_id: str
    status: str
    response_message: str


# /admin endpoint types
class AdminCommandRequest(TypedDict):
    """Admin command request."""

    command: str
    user_id: int
    parameters: dict[str, JSONValue]


class AdminCommandResponse(SuccessResponse):
    """Admin command response."""

    command: str
    result: JSONValue
    execution_time: float


class AdminUserStats(TypedDict):
    """User statistics for admin."""

    user_id: int
    message_count: int
    last_active: str
    status: str


class AdminStatsResponse(SuccessResponse):
    """Admin statistics response."""

    total_users: int
    active_users: int
    total_messages: int
    top_users: list[AdminUserStats]


# /memory endpoint types
class MemoryEntry(TypedDict):
    """Memory entry data."""

    id: str
    content: str
    timestamp: str
    importance: float
    tags: list[str]
    user_id: int


class MemorySearchRequest(TypedDict):
    """Memory search request."""

    query: str
    user_id: int
    limit: int
    importance_threshold: float


class MemoryResponse(SuccessResponse):
    """Memory response."""

    memories: list[MemoryEntry]
    total_found: int
    query_time: float


class MemoryCreateRequest(TypedDict):
    """Memory creation request."""

    content: str
    user_id: int
    importance: float
    tags: list[str]
    context: dict[str, JSONValue]


# /rag endpoint types
class RAGSearchRequest(TypedDict):
    """RAG search request."""

    query: str
    user_id: int
    max_results: int
    min_relevance: float


class RAGDocument(TypedDict):
    """RAG document result."""

    content: str
    source: str
    relevance_score: float
    metadata: dict[str, JSONValue]


class RAGResponse(SuccessResponse):
    """RAG search response."""

    results: list[RAGDocument]
    query: str
    total_results: int
    search_time: float


class RAGLearnRequest(TypedDict):
    """RAG learn request."""

    content: str
    source: str
    metadata: dict[str, JSONValue]
    user_id: int


# /event endpoint types
class EventData(TypedDict):
    """Event data structure."""

    event_type: str
    user_id: int
    timestamp: str
    data: dict[str, JSONValue]


class EventResponse(SuccessResponse):
    """Event operation response."""

    event_id: str
    processed: bool
    event_type: str


class EventsListResponse(SuccessResponse):
    """Events list response."""

    events: list[EventData]
    total: int
    page: int
    per_page: int


# /analytics endpoint types
class AnalyticsMetrics(TypedDict):
    """Analytics metrics data."""

    users: int
    messages: int
    commands: int
    errors: int
    uptime: str


class AnalyticsResponse(SuccessResponse):
    """Analytics response."""

    metrics: AnalyticsMetrics
    period: str
    timestamp: str


# /webapp endpoint types
class WebAppAuthRequest(TypedDict):
    """Webapp authentication request."""

    user_id: int
    token: str


class WebAppAuthResponse(SuccessResponse):
    """Webapp authentication response."""

    session_token: str
    expires_at: str
    permissions: list[str]


# WebSocket types
class WebSocketMessage(TypedDict):
    """WebSocket message structure."""

    type: str
    data: dict[str, JSONValue]
    timestamp: str
    message_id: str


class WebSocketResponse(TypedDict):
    """WebSocket response structure."""

    type: str
    data: Union[dict[str, JSONValue], list[dict[str, JSONValue]], str]
    success: Union[str, list[dict[str, str]], bool]
    timestamp: str


# Utility types
class APIKeyInfo(TypedDict):
    """API key information."""

    key_id: str
    name: str
    permissions: list[str]
    expires_at: str
    last_used: str


class PaginationInfo(TypedDict):
    """Pagination information."""

    page: int
    per_page: int
    total: int
    total_pages: int
    has_next: bool
    has_prev: bool


# Error codes and messages
class ErrorCodes:
    """Standard error codes for API responses."""

    AUTHENTICATION_FAILED = "AUTH_001"
    AUTHORIZATION_FAILED = "AUTH_002"
    INVALID_REQUEST = "REQ_001"
    RESOURCE_NOT_FOUND = "RES_001"
    RATE_LIMIT_EXCEEDED = "RATE_001"
    INTERNAL_ERROR = "INT_001"
    VALIDATION_ERROR = "VAL_001"
    DATABASE_ERROR = "DB_001"
    EXTERNAL_SERVICE_ERROR = "EXT_001"


# HTTP Status codes for different response types
class StatusCodes:
    """HTTP status codes for API responses."""

    SUCCESS = 200
    CREATED = 201
    ACCEPTED = 202
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    METHOD_NOT_ALLOWED = 405
    RATE_LIMITED = 429
    INTERNAL_ERROR = 500
    SERVICE_UNAVAILABLE = 503


# Request validation types
class ValidationRule(TypedDict):
    """Validation rule for request parameters."""

    type: str  # "string", "int", "float", "bool", "email", "uuid"
    required: bool
    min_length: int
    max_length: int
    min_value: int
    max_value: int
    pattern: str


class RequestSchema(TypedDict):
    """Request validation schema."""

    properties: dict[str, ValidationRule]
    required: list[str]
    additional_properties: bool


# Common utility types
class TimestampedDict(TypedDict):
    """Base type for timestamped dictionaries."""

    created_at: str
    updated_at: str


class UserScopedDict(TimestampedDict):
    """Base type for user-scoped dictionaries."""

    user_id: int


class MetadataDict(TypedDict, total=False):
    """Generic metadata dictionary."""

    source: str
    version: str
    tags: list[str]
    metadata: dict[str, JSONValue]
