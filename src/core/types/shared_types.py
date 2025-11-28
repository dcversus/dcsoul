"""Shared type definitions used across multiple modules."""

from typing import Any, TypedDict, Union

# Basic JSON value type
JSONValue = Union[
    str, int, float, bool, None, dict[str, "JSONValue"], list["JSONValue"]
]

# JSON object type
JSONObject = dict[str, JSONValue]

# User ID type
UserID = Union[int, str]

# Memory ID type
MemoryID = Union[int, str]


# RPG-related types
class GameSessionData(TypedDict, total=False):
    """Game session data structure."""

    hidden_context: dict[str, Any]
    game_state: dict[str, Any]
    world_data: dict[str, Any]


class CharacterData(TypedDict, total=False):
    """Character data structure."""

    character_class: str
    character_description: str
    stats: dict[str, int]
    inventory: dict[str, Any]
    health_points: int
    mana_points: int


class NarrativeUpdate(TypedDict):
    """Narrative update structure."""

    message: str
    suggested_actions: JSONValue


class PlayerUpdates(TypedDict, total=False):
    """Player state update structure."""

    health_points: int
    mana_points: int
    current_location: str
    inventory: dict[str, Any]
    stats: dict[str, int]


class SessionState(TypedDict, total=False):
    """Session state structure."""

    session_id: str
    current_step: int
    game_state: dict[str, Any]
    players: list[dict[str, Any]]
