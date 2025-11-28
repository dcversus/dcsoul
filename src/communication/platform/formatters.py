"""Cross-platform message formatters.

Unified message formatting for Telegram, Discord, and HTTP platforms.
"""

from typing import Union, cast

from typing_extensions import NotRequired, TypedDict

# Import TypedDict and NotRequired from typing_extensions

# Core JSON value types
JSONValue = Union[
    str,
    int,
    float,
    bool,
    None,
    list["JSONValue"],
    dict[str, "JSONValue"],
]
JSONObject = dict[str, JSONValue]
JSONArray = list[JSONValue]


class PlatformTypedDict(TypedDict, total=False):
    """Platform information."""

    name: str  # "telegram", "discord", "http"
    chat_id: str
    user_id: str


class PlatformMessageTypedDict(TypedDict, total=False):
    """Unified message format for all platforms."""

    text: str
    platform: str  # "telegram", "discord", "http"
    buttons: NotRequired[list["ButtonTypedDict"]]
    image_url: NotRequired[str]
    reply_to: NotRequired[str]
    metadata: NotRequired[JSONObject]


class ButtonTypedDict(TypedDict, total=False):
    """Button definition for platforms."""

    text: str
    callback_data: NotRequired[str]
    url: NotRequired[str]


class TelegramMessageTypedDict(TypedDict, total=False):
    """Telegram-specific message format."""

    text: str
    parse_mode: str
    reply_markup: NotRequired["TelegramReplyMarkupTypedDict"]


class TelegramReplyMarkupTypedDict(TypedDict, total=False):
    """Telegram inline keyboard markup."""

    inline_keyboard: list[list["TelegramButtonTypedDict"]]


class TelegramButtonTypedDict(TypedDict, total=False):
    """Telegram button definition."""

    text: str
    callback_data: str


class DiscordMessageTypedDict(TypedDict, total=False):
    """Discord-specific message format."""

    content: str
    components: NotRequired[list["DiscordComponentTypedDict"]]
    flags: int


class DiscordComponentTypedDict(TypedDict, total=False):
    """Discord UI component."""

    type: int  # 1 = Action Row
    components: list["DiscordButtonTypedDict"]


class DiscordButtonTypedDict(TypedDict, total=False):
    """Discord button definition."""

    type: int  # 2 = Button
    label: str
    custom_id: str
    style: int  # 1 = Primary


class HTTPMessageTypedDict(TypedDict, total=False):
    """HTTP-specific message format."""

    text: str
    platform: str
    buttons: NotRequired[list[ButtonTypedDict]]
    metadata: NotRequired[JSONObject]


# Event data structures from external APIs
class TelegramMessageDataTypedDict(TypedDict, total=False):
    """Raw Telegram message data."""

    from_: NotRequired["TelegramUserTypedDict"]
    chat: NotRequired["TelegramChatTypedDict"]
    text: NotRequired[str]


class TelegramUserTypedDict(TypedDict, total=False):
    """Telegram user data."""

    id: int
    username: NotRequired[str]


class TelegramChatTypedDict(TypedDict, total=False):
    """Telegram chat data."""

    id: int
    type: str


class DiscordMemberTypedDict(TypedDict, total=False):
    """Discord member data."""

    user: NotRequired["DiscordUserTypedDict"]


class DiscordUserTypedDict(TypedDict, total=False):
    """Discord user data."""

    id: str
    username: NotRequired[str]


class DiscordDataTypedDict(TypedDict, total=False):
    """Discord interaction data."""

    options: NotRequired[list["DiscordOptionTypedDict"]]


class DiscordOptionTypedDict(TypedDict, total=False):
    """Discord option data."""

    value: NotRequired[str]


class EventParsedTypedDict(TypedDict, total=False):
    """Unified event format after parsing."""

    platform: str
    user_id: str
    chat_id: NotRequired[str]
    channel_id: NotRequired[str]
    guild_id: NotRequired[str]
    text: str
    is_private: bool
    username: NotRequired[str]
    callback_data: NotRequired[str]
    metadata: NotRequired[JSONObject]


class MessageFormatter:
    """Cross-platform message formatter."""

    @staticmethod
    def format_for_platform(
        message: PlatformMessageTypedDict,
    ) -> Union[TelegramMessageTypedDict, DiscordMessageTypedDict, HTTPMessageTypedDict]:
        """Format message for specific platform."""
        platform = message["platform"]

        if platform == "telegram":
            return MessageFormatter._format_telegram(message)
        elif platform == "discord":
            return MessageFormatter._format_discord(message)
        elif platform == "http":
            return MessageFormatter._format_http(message)
        else:
            raise ValueError(f"Unsupported platform: {platform}")

    @staticmethod
    def _format_telegram(message: PlatformMessageTypedDict) -> TelegramMessageTypedDict:
        """Format for Telegram Bot API."""
        result = cast(
            "TelegramMessageTypedDict",
            {
                "text": message["text"],
                "parse_mode": "HTML",
            },
        )

        buttons = message.get("buttons")
        if buttons:
            result["reply_markup"] = cast(
                "TelegramReplyMarkupTypedDict",
                {
                    "inline_keyboard": [
                        [
                            cast(
                                "TelegramButtonTypedDict",
                                {
                                    "text": btn["text"],
                                    "callback_data": btn.get(
                                        "callback_data", btn["text"]
                                    ),
                                },
                            )
                            for btn in buttons
                        ]
                    ]
                },
            )

        return result

    @staticmethod
    def _format_discord(message: PlatformMessageTypedDict) -> DiscordMessageTypedDict:
        """Format for Discord Bot API."""
        result = cast(
            "DiscordMessageTypedDict", {"content": message["text"], "flags": 0}
        )

        buttons = message.get("buttons")
        if buttons:
            # Discord uses components for buttons
            result["components"] = [
                cast(
                    "DiscordComponentTypedDict",
                    {
                        "type": 1,  # Action Row
                        "components": [
                            cast(
                                "DiscordButtonTypedDict",
                                {
                                    "type": 2,  # Button
                                    "label": btn["text"],
                                    "custom_id": btn.get("callback_data", btn["text"]),
                                    "style": 1,  # Primary
                                },
                            )
                            for btn in buttons
                        ],
                    },
                )
            ]

        return result

    @staticmethod
    def _format_http(message: PlatformMessageTypedDict) -> HTTPMessageTypedDict:
        """Format for HTTP API responses."""
        result = cast(
            "HTTPMessageTypedDict", {"text": message["text"], "platform": "http"}
        )

        buttons = message.get("buttons")
        if buttons:
            result["buttons"] = buttons

        metadata = message.get("metadata")
        if metadata:
            result["metadata"] = metadata

        return result


class EventHandler:
    """Handle platform-specific events."""

    @staticmethod
    def parse_event(platform: str, event_data: JSONObject) -> EventParsedTypedDict:
        """Parse platform-specific event to unified format."""
        if platform == "telegram":
            return EventHandler._parse_telegram_event(event_data)
        elif platform == "discord":
            return EventHandler._parse_discord_event(event_data)
        elif platform == "http":
            return EventHandler._parse_http_event(event_data)
        else:
            raise ValueError(f"Unsupported platform: {platform}")

    @staticmethod
    def _parse_telegram_event(event: JSONObject) -> EventParsedTypedDict:
        """Parse Telegram update."""
        message_data = cast("TelegramMessageDataTypedDict", event.get("message", {}))
        from_data = message_data.get("from_", {})
        chat_data = message_data.get("chat", {})

        # Get callback query data if present
        callback_query = event.get("callback_query")
        callback_data = None
        if isinstance(callback_query, dict):
            callback_data = callback_query.get("data")

        return EventParsedTypedDict(
            platform="telegram",
            user_id=str(from_data.get("id", "")),
            chat_id=str(chat_data.get("id", "")),
            text=message_data.get("text", ""),
            is_private=chat_data.get("type") == "private",
            username=from_data.get("username") or "",
            callback_data=str(callback_data) if callback_data else "",
        )

    @staticmethod
    def _parse_discord_event(event: JSONObject) -> EventParsedTypedDict:
        """Parse Discord interaction."""
        member_data = cast("DiscordMemberTypedDict", event.get("member", {}))
        user_data = member_data.get("user", {})
        data_obj = cast("DiscordDataTypedDict", event.get("data", {}))
        options = data_obj.get("options", [])

        # Get the first option's value if available
        text_value = ""
        if options and len(options) > 0:
            text_value = options[0].get("value", "")

        # Safely extract string values
        channel_id = event.get("channel_id")
        guild_id = event.get("guild_id")

        return EventParsedTypedDict(
            platform="discord",
            user_id=user_data.get("id", ""),
            channel_id=str(channel_id) if channel_id else "",
            guild_id=str(guild_id) if guild_id else "",
            text=text_value,
            is_private=False,  # Discord DMs handled differently
            username=user_data.get("username") or "",
        )

    @staticmethod
    def _parse_http_event(event: JSONObject) -> EventParsedTypedDict:
        """Parse HTTP call event."""
        # Safely extract and cast values
        user_id = event.get("user_id")
        message = event.get("message")
        username = event.get("username")
        metadata = event.get("metadata")

        return EventParsedTypedDict(
            platform="http",
            user_id=str(user_id) if user_id else "",
            text=str(message) if message else "",
            is_private=True,
            username=str(username) if username else "",
            metadata=metadata if isinstance(metadata, dict) else {},
        )
