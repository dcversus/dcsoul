"""Type definitions for robo-friendship functionality."""

from enum import Enum
from typing import TypedDict, Union


class AccountLinkStatus(str, Enum):
    """Account linking status enumeration."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class FriendshipStatus(str, Enum):
    """Friendship status enumeration."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    BLOCKED = "blocked"
    TERMINATED = "terminated"


class PlatformType(str, Enum):
    """Platform type enumeration."""

    WEB = "web"
    TELEGRAM = "telegram"
    DISCORD = "discord"
    API = "api"


class RoboFriendshipError(Exception):
    """Base exception for robo-friendship functionality."""


class AccountLinkResponse(TypedDict, total=False):
    """Account linking response type."""

    success: bool
    message: str
    user_id: Union[int, None]
    platform: Union[str, None]
    pin_code: Union[str, None]
    status: Union[str, None]
    error: Union[str, None]


class RoboFriendshipCommandResponse(TypedDict, total=False):
    """Robo-friendship command response type."""

    success: bool
    message: str
    data: Union[dict, None]
    error: Union[str, None]


class RoboFriendshipListResponse(TypedDict, total=False):
    """Robo-friendship list response type."""

    success: bool
    friends: Union[list[dict], None]
    count: Union[int, None]
    message: Union[str, None]
    error: Union[str, None]


class RoboFriendshipStats(TypedDict, total=False):
    """Robo-friendship statistics type."""

    total_friends: int
    pending_requests: int
    active_friendships: int
    platform_stats: dict[str, int]
    last_activity: Union[str, None]


class EventType(str, Enum):
    """Event type enumeration for robo-friendship events."""

    HANDSHAKE = "handshake"
    RUMORS = "rumors"
    BLOCK = "block"
    UNBLOCK = "unblock"
    ACCOUNT_LINK = "account_link"
    ACCOUNT_UNLINK = "account_unlink"
    FRIENDSHIP_CREATED = "friendship_created"
    FRIENDSHIP_UPDATED = "friendship_updated"
    FRIENDSHIP_TERMINATED = "friendship_terminated"


class HandshakeError(Exception):
    """Exception for handshake errors."""


class HandshakePayload(TypedDict, total=False):
    """Handshake payload type definition."""

    name: str
    base_url: str
    version: str
    capabilities: list[str]
    signature: str
    timestamp: str


class RoboFriendshipConfig(TypedDict):
    """Robo-friendship configuration type definition."""

    max_friends: int
    enable_handshake: bool
    enable_rumors: bool
    handshake_timeout: int
    rumor_interval: int
    allowed_domains: list[str]


class RoboFriendshipCreate(TypedDict, total=False):
    """Robo-friendship creation data type definition."""

    name: str
    base_url: str
    status: str
    capabilities: list[str]
    last_handshake: Union[str, None]


class RoboFriendshipUpdate(TypedDict, total=False):
    """Robo-friendship update data type definition."""

    name: Union[str, None]
    status: Union[str, None]
    capabilities: Union[list[str], None]
    last_handshake: Union[str, None]
    last_rumor_exchange: Union[str, None]
    metadata: Union[dict, None]


class RumorsPayload(TypedDict, total=False):
    """Rumors payload type definition."""

    rumors: list[dict]
    source_agent: str
    timestamp: str
    signature: str


class ValidationResult(TypedDict, total=False):
    """Validation result type definition."""

    valid: bool
    error: Union[str, None]
    details: Union[dict, None]


class RoboFriendshipEvent(TypedDict, total=False):
    """Robo-friendship event type definition."""

    id: int
    event_type: str
    payload: dict
    timestamp: str
    friendship_id: Union[int, None]


class AccountLinkError(Exception):
    """Exception for account linking errors."""
