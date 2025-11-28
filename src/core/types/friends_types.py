"""Type definitions for friends functionality."""

from typing import TypedDict, Union


class DiscordNotificationPayload(TypedDict, total=False):
    """Discord notification payload type definition."""

    notification_type: str
    user_id: int
    friend_id: int
    message: str
    embed_data: dict
    timestamp: str


class FriendListEntry(TypedDict, total=False):
    """Friend list entry type definition."""

    friend_id: int
    friendship_date: str
    status: str
    last_interaction: str
    is_active: bool
    display_name: str
    avatar_url: Union[str, None]


class FriendRequestData(TypedDict, total=False):
    """Friend request data type definition."""

    request_id: str
    from_user: int
    to_user: int
    status: str
    created_at: str
    message: str
    responded_at: Union[str, None]
    response_message: Union[str, None]


class DiscordFriendConfig(TypedDict):
    """Discord friend configuration type definition."""

    max_friends_per_user: int
    request_timeout_hours: int
    enable_friend_requests: bool
    auto_accept_friends: bool
    notification_settings: dict


class DiscordFriendResponse(TypedDict, total=False):
    """Discord friend response type definition."""

    success: bool
    message: str
    error: Union[str, None]
    data: dict
    user_id: int
    platform: str
    operation: str
    request_id: Union[str, None]


# Generic JSON data type
JSONData = dict[str, object]
