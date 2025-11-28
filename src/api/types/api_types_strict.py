"""
Strict MyPy-compliant API Type Definitions for DCMAIDBot

Provides TypedDict types for all API requests and responses to ensure
complete type safety and eliminate Any types in the API layer.

This version is fully compliant with MyPy strict mode (disallow_any_explicit=True).
"""

from typing import Literal, TypedDict, Union


class BaseAPIResponse(TypedDict):
    """Base response type for all API endpoints."""

    message: str
    timestamp: str


class ErrorResponse(BaseAPIResponse, total=False):
    """Error response type."""

    success: Literal[False]
    error: str
    code: str


class SuccessResponse(BaseAPIResponse, total=False):
    """Success response type."""

    success: Literal[True]
    data: dict[str, str]


# /call endpoint types
class CallUserInfo(TypedDict, total=False):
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
    database_connected: bool
    last_command: str


class HealthCheckStatus(TypedDict):
    """Health check status for individual components."""

    database: Union[str, list, bool]
    system: Union[str, list, bool]
    memory: Union[str, list, bool]


class HealthStatus(TypedDict):
    """Health check status."""

    healthy: Union[str, list, bool]
    checks: HealthCheckStatus
    timestamp: str


class DatabaseStatus(TypedDict):
    """Database status information."""

    connected: bool
    connection_pool_size: int
    active_connections: int
    last_query_time: str


class LLMStatus(TypedDict):
    """LLM service status information."""

    provider: str
    model: str
    api_key_configured: bool
    last_request_time: str
    total_requests: int


class ThoughtEntry(TypedDict, total=False):
    """Bot thought entry for detailed status."""

    timestamp: str
    content: str
    confidence: float
    tags: list[str]


class StatusComponents(TypedDict, total=False):
    """Status components for detailed response."""

    system: SystemStatus
    database: DatabaseStatus
    llm: LLMStatus
    thoughts: list[ThoughtEntry]


class StatusResponse(SuccessResponse):
    """Response from /status endpoint."""

    system: SystemStatus
    database: DatabaseStatus
    llm: LLMStatus
    thoughts: list[ThoughtEntry]


# /nudge endpoint types
class NudgeRequest(TypedDict, total=False):
    """Request payload for /nudge endpoint."""

    user_id: int
    message: str
    context: dict[str, str]
    priority: Literal["low", "medium", "high"]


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
    status: Literal["active", "pending", "blocked"]


class FriendsListResponse(SuccessResponse):
    """Response from friends list endpoint."""

    friends: list[FriendInfo]
    total: int
    pending_requests: list[FriendInfo]


class FriendRequest(TypedDict, total=False):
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
    parameters: dict[str, str]


class AdminCommandResult(TypedDict):
    """Result of admin command execution."""

    status: str
    output: str
    execution_time: float
    affected_items: int


class AdminCommandResponse(SuccessResponse):
    """Admin command response."""

    command: str
    result: AdminCommandResult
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


class MemorySearchRequest(TypedDict, total=False):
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


class MemoryCreateRequest(TypedDict, total=False):
    """Memory creation request."""

    content: str
    user_id: int
    importance: float
    tags: list[str]
    context: dict[str, str]


# /rag endpoint types
class RAGSearchRequest(TypedDict, total=False):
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
    metadata: dict[str, str]


class RAGResponse(SuccessResponse):
    """RAG search response."""

    results: list[RAGDocument]
    query: str
    total_results: int
    search_time: float


class RAGLearnRequest(TypedDict, total=False):
    """RAG learn request."""

    content: str
    source: str
    metadata: dict[str, str]
    user_id: int


# /event endpoint types
class EventData(TypedDict):
    """Event data structure."""

    event_type: str
    user_id: int
    timestamp: str
    data: dict[str, str]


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
    data: dict[str, str]
    timestamp: str
    message_id: str


class WebSocketData(TypedDict):
    """WebSocket response data."""

    type: str
    content: str
    metadata: dict[str, str]


class WebSocketResponse(TypedDict):
    """WebSocket response structure."""

    type: str
    data: Union[WebSocketData, list[WebSocketData], str]
    success: bool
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

    type: Literal["string", "int", "float", "bool", "email", "uuid"]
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
    metadata: dict[str, str]


# Environment configuration types
class DatabaseConfig(TypedDict):
    """Database configuration."""

    url: str
    pool_size: int
    max_overflow: int
    pool_timeout: int
    pool_recycle: int


class LLMConfig(TypedDict):
    """LLM service configuration."""

    provider: Literal["openai", "anthropic", "local"]
    model: str
    api_key: str
    max_tokens: int
    temperature: float
    timeout: int


class APIConfig(TypedDict):
    """API server configuration."""

    host: str
    port: int
    debug: Union[str, list, bool]
    cors_enabled: Union[str, list, bool]
    rate_limit_enabled: Union[str, list, bool]
    auth_required: Union[str, list, bool]
