"""Comprehensive type definitions for Telegram Webapp Mini-Game system.

This module defines all TypedDict and type aliases needed for type-safe
webapp operations, token authentication, event emission, and configuration.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import (
    Literal,
    Optional,
    TypedDict,
    Union,
)

# Import base types to avoid duplication
from .base_types import JSONObject

UTC = timezone.utc

# ============================================================================
# WEBAPP CONFIGURATION TYPES
# ============================================================================


class WebappConfig(TypedDict):
    """Configuration for the webapp system."""

    max_token_age_hours: int
    allowed_event_types: list[str]
    rate_limit_per_minute: int
    rate_limit_per_hour: int
    enable_admin_only: bool
    debug_mode: bool
    allowed_origins: list[str]
    session_timeout_minutes: int
    max_events_per_session: int


# ============================================================================
# USER DATA TYPES
# ============================================================================


class WebappUserData(TypedDict):
    """User session data for webapp interactions."""

    user_id: int
    username: Union[str, None]
    first_name: Union[str, None]
    last_name: Union[str, None]
    language_code: Union[str, None]
    is_premium: Union[bool, None]
    is_bot: bool
    chat_id: Union[int, None]
    session_id: str
    session_started_at: str
    last_activity_at: str
    events_count: int
    is_admin: bool


# ============================================================================
# EVENT TYPES
# ============================================================================


class WebappEventMetadata(TypedDict, total=False):
    """Optional metadata for webapp events."""

    screen_size: Union[dict[str, int], None]
    user_agent: Union[str, None]
    timezone: Union[str, None]
    language: Union[str, None]
    platform: Union[str, None]
    source: Union[str, None]
    campaign: Union[str, None]
    referrer: Union[str, None]


class WebappEvent(TypedDict):
    """Core event structure for webapp interactions."""

    id: str
    type: Literal[
        "button_click",
        "input_change",
        "page_load",
        "page_unload",
        "form_submit",
        "game_action",
        "error",
        "custom",
    ]
    data: JSONObject
    timestamp: int
    user_id: int
    session_id: str
    event_subtype: Union[str, None]
    metadata: Union[WebappEventMetadata, None]
    chat_id: Union[int, None]


# ============================================================================
# TOKEN TYPES
# ============================================================================


class WebappTokenData(TypedDict):
    """Token data structure for webapp authentication."""

    token_id: str
    user_id: int
    admin_id: Union[int, None]
    token_type: Literal["session", "admin", "api"]
    permissions: list[str]
    created_at: str
    expires_at: str
    last_used_at: Union[str, None]
    usage_count: int
    max_uses: Union[int, None]
    is_active: bool
    metadata: Union[JSONObject, None]


class WebappTokenValidationResult(TypedDict):
    """Result of token validation."""

    is_valid: bool
    user_data: Union[WebappUserData, None]
    token_data: Union[WebappTokenData, None]
    error: Union[str, None]
    error_code: Union[
        Literal[
            "TOKEN_EXPIRED",
            "TOKEN_INVALID",
            "TOKEN_REVOKED",
            "USER_NOT_FOUND",
            "PERMISSION_DENIED",
            "RATE_LIMITED",
        ],
        None,
    ]


# ============================================================================
# EVENT EMITTER TYPES
# ============================================================================


class EventEmitterConfig(TypedDict):
    """Configuration for event emitter system."""

    batch_size: int
    flush_interval_ms: int
    retry_attempts: int
    retry_delay_ms: int
    enable_compression: bool
    enable_encryption: bool
    queue_size_limit: int
    enable_persistence: bool


class WebappEventBatch(TypedDict):
    """Batch of events for efficient processing."""

    batch_id: str
    events: list[WebappEvent]
    created_at: str
    sent_at: Union[str, None]
    acknowledged_at: Union[str, None]
    retry_count: int
    is_processed: bool


# ============================================================================
# WEBAPP STATE TYPES
# ============================================================================


class WebappSessionState(TypedDict):
    """Current state of a webapp session."""

    session_id: str
    user_id: int
    current_screen: str
    screen_history: list[str]
    game_state: Union[JSONObject, None]
    user_preferences: dict[str, Union[str, bool, int]]
    temporary_data: JSONObject
    error_state: Union[dict[str, str], None]
    last_interaction: str
    is_active: bool


class WebappState(TypedDict):
    """Complete webapp system state."""

    config: WebappConfig
    active_sessions: dict[str, WebappSessionState]
    event_queue: list[WebappEvent]
    active_tokens: dict[str, WebappTokenData]
    system_metrics: dict[str, Union[int, float, str]]
    last_cleanup: str


# ============================================================================
# API REQUEST/RESPONSE TYPES
# ============================================================================


class WebappEventSubmissionRequest(TypedDict):
    """Request structure for event submission."""

    events: list[WebappEvent]
    token: str
    session_id: str
    client_timestamp: int
    checksum: Union[str, None]


class WebappEventSubmissionResponse(TypedDict):
    """Response structure for event submission."""

    success: bool
    accepted_events: int
    rejected_events: int
    errors: list[str]
    batch_id: Union[str, None]
    next_allowed_at: Union[int, None]


class WebappStatusResponse(TypedDict):
    """Response structure for webapp status endpoint."""

    status: Literal["healthy", "degraded", "unhealthy"]
    version: str
    uptime_seconds: int
    active_sessions: int
    events_processed_today: int
    system_load: Union[dict[str, float], None]
    last_error: Union[str, None]


# ============================================================================
# GAME STATE TYPES
# ============================================================================


class WebappGameState(TypedDict):
    """Game state for mini-games."""

    game_id: str
    game_type: Literal["domik", "puzzle", "adventure", "custom"]
    current_level: int
    score: int
    lives: int
    inventory: list[str]
    achievements: list[str]
    game_data: JSONObject
    last_action: Union[str, None]
    is_paused: bool
    is_completed: bool
    started_at: str
    last_played_at: str


# ============================================================================
# FILE OPERATION TYPES (for Domik tool)
# ============================================================================


class WebappFileOperationRequest(TypedDict):
    """Request structure for file operations."""

    operation: Literal["read", "write", "list", "delete", "exists"]
    path: str
    content: Union[str, None]
    token: str
    session_id: str
    options: Union[dict[str, Union[bool, int, str]], None]


class WebappFileOperationResponse(TypedDict):
    """Response structure for file operations."""

    success: bool
    operation: str
    path: str
    data: Union[str, list[str], None]
    size: Union[int, None]
    modified_at: Union[str, None]
    error: Union[str, None]
    permissions: Union[list[str], None]


# ============================================================================
# REALTIME P2P TYPES
# ============================================================================


class WebappP2PMessage(TypedDict):
    """Message structure for P2P communication."""

    message_id: str
    from_session: str
    to_session: Union[str, None]
    room_id: Union[str, None]
    message_type: Literal["game_action", "chat", "state_sync", "custom"]
    payload: JSONObject
    timestamp: int
    requires_ack: bool
    ttl_seconds: Union[int, None]


class WebappP2PRoomInfo(TypedDict):
    """Information about a P2P room."""

    room_id: str
    name: str
    created_by: int
    created_at: str
    max_players: int
    current_players: list[str]
    game_type: str
    is_private: bool
    password_hash: Union[str, None]
    metadata: Union[JSONObject, None]


# ============================================================================
# NOTIFICATION TYPES
# ============================================================================


class WebappNotification(TypedDict):
    """Notification structure for webapp users."""

    notification_id: str
    user_id: int
    session_id: Union[str, None]
    type: Literal["info", "success", "warning", "error", "game"]
    title: str
    message: str
    action_url: Union[str, None]
    action_text: Union[str, None]
    icon: Union[str, None]
    priority: Literal["low", "normal", "high", "urgent"]
    expires_at: Union[str, None]
    is_read: bool
    created_at: str


# ============================================================================
# ANALYTICS TYPES
# ============================================================================


class WebappAnalyticsEvent(TypedDict):
    """Analytics event structure."""

    event_name: str
    event_category: Literal["user", "game", "system", "error"]
    event_action: str
    event_label: Union[str, None]
    event_value: Union[float, None]
    custom_parameters: Union[JSONObject, None]
    user_id: int
    session_id: str
    timestamp: int
    screen: Union[str, None]


class WebappUserMetrics(TypedDict):
    """User performance and engagement metrics."""

    user_id: int
    session_count: int
    total_session_time_seconds: int
    events_generated: int
    games_played: int
    achievements_unlocked: int
    last_active_at: str
    retention_days: int
    preferred_game_types: list[str]
    error_rate: float


# ============================================================================
# DATACLASSES FOR VALIDATION
# ============================================================================


@dataclass
class ValidatedWebappEvent:
    """Validated and processed webapp event."""

    event: WebappEvent
    is_valid: bool
    validation_errors: list[str]
    processing_time_ms: int
    timestamp: datetime


@dataclass
class WebappSession:
    """Active webapp session with validation."""

    session_id: str
    user_id: int
    created_at: datetime
    last_activity: datetime
    event_count: int
    is_active: bool
    current_screen: str
    metadata: dict[
        str,
        Union[
            str, int, bool, float, list[str], dict[str, Union[str, int, bool, float]]
        ],
    ]

    def __post_init__(self) -> None:
        """Validate session data after initialization."""
        if not self.session_id:
            raise ValueError("Session ID cannot be empty")
        if self.user_id <= 0:
            raise ValueError("User ID must be positive")
        if not isinstance(self.event_count, int) or self.event_count < 0:
            raise ValueError("Event count must be non-negative integer")


@dataclass
class WebappToken:
    """Webapp authentication token with validation."""

    token_id: str
    user_id: int
    token_type: Literal["session", "admin", "api"]
    created_at: datetime
    expires_at: datetime
    is_active: bool
    permissions: list[str]
    usage_count: int = 0
    max_uses: Union[int, None] = None

    def __post_init__(self) -> None:
        """Validate token data after initialization."""
        if not self.token_id:
            raise ValueError("Token ID cannot be empty")
        if self.user_id <= 0:
            raise ValueError("User ID must be positive")
        if self.created_at >= self.expires_at:
            raise ValueError("Expiration must be after creation")
        if self.max_uses and self.max_uses <= 0:
            raise ValueError("Max uses must be positive if specified")

    def is_expired(self) -> bool:
        """Check if token is expired."""

        now = datetime.now(UTC)
        # Handle both timezone-aware and naive datetime objects
        if self.expires_at.tzinfo is None:
            expires_at = self.expires_at.replace(tzinfo=UTC)
        else:
            expires_at = self.expires_at
        return now > expires_at

    def is_usage_exceeded(self) -> bool:
        """Check if token usage limit is exceeded."""
        return self.max_uses is not None and self.usage_count >= self.max_uses

    def is_valid(self) -> bool:
        """Check if token is valid (not expired, active, usage not exceeded)."""
        return self.is_active and not self.is_expired() and not self.is_usage_exceeded()


# ============================================================================
# TYPE ALIASES FOR COMMON OPERATIONS
# ============================================================================

# Function signatures
TokenGenerator = Callable[[int, datetime], str]
TokenValidator = Callable[[str], WebappTokenValidationResult]
EventHandler = Callable[[WebappEvent], Union[bool, ValidatedWebappEvent]]
SessionManager = Callable[[str, int], WebappSession]

# Database field types
WebappConfigField = dict[str, Union[int, bool, str, list[str]]]
WebappMetadataField = Optional[
    dict[
        str,
        Union[
            str,
            int,
            bool,
            float,
            list[Union[str, int]],
            dict[str, Union[str, int, bool, float]],
        ],
    ]
]
WebappPermissionsField = list[Literal["read", "write", "admin", "game", "analytics"]]

# API field types
EventResponseField = dict[str, Union[bool, int, list[str], Union[str, None]]]
StatusResponseField = Union[
    dict[str, Union[str, int, float, bool]],
    dict[str, dict[str, Union[str, int, float, bool]]],
    None,
]
