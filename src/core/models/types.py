"""Simplified type definitions for JSON columns in database models."""

from dataclasses import dataclass
from typing import Any, TypedDict, Union

# For Python 3.9 compatibility, always use typing_extensions for TypeAlias
from typing_extensions import TypeAlias

# Core primitive types for JSON fields - use string annotations to avoid circular refs
JSONValue: TypeAlias = (
    "Union[str, int, float, bool, None, list['JSONValue'], dict[str, 'JSONValue']]"
)
JSONObject: TypeAlias = "dict[str, JSONValue]"
JSONArray: TypeAlias = "list[JSONValue]"


# Simple TypedDict definitions that are actually used
class MessageTypedDict(TypedDict, total=False):
    id: int
    user_id: int
    chat_id: int
    message_id: int
    text: Union[str, None]
    message_type: str
    language: Union[str, None]
    timestamp: str


class UserTypedDict(TypedDict, total=False):
    id: int
    telegram_id: int
    username: Union[str, None]
    first_name: Union[str, None]
    last_name: Union[str, None]
    is_friend: bool
    language_code: Union[str, None]
    created_at: str
    updated_at: str


class MemoryTypedDict(TypedDict, total=False):
    id: int
    user_id: int
    content: str
    memory_type: str
    created_at: str
    updated_at: str


class FactTypedDict(TypedDict, total=False):
    id: int
    user_id: int
    content: str
    fact_type: str
    created_at: str
    updated_at: str


class EventTypedDict(TypedDict, total=False):
    id: int
    event_type: str
    payload: JSONObject
    user_id: Union[int, None]
    room_id: Union[str, None]
    processed: bool
    created_at: str


class StatTypedDict(TypedDict, total=False):
    id: int
    user_id: int
    stat_type: str
    value: Union[int, float, str]
    extra_data: Union[dict[str, Any], None]
    created_at: str
    updated_at: str


class StatExtraData(TypedDict, total=False):
    metadata: dict[str, JSONValue]
    tags: list[str]
    source: str


@dataclass
class EmbeddingData:
    vector: list[float]
    model: str = "text-embedding-ada-002"
    dimensions: int = 1536

    def __post_init__(self) -> None:
        if not isinstance(self.vector, list):
            raise TypeError("Embedding vector must be a list")
        if not all(isinstance(x, (int, float)) for x in self.vector):
            raise TypeError("Embedding vector must contain only numbers")


# Union type aliases
UnionMemoryTypedDict = Union[MemoryTypedDict]
UnionEventTypedDict = Union[EventTypedDict]


# MCP Protocol Types
class MCPToolParameter(TypedDict, total=False):
    type: str
    properties: dict[str, JSONValue]
    required: list[str]


class MCPToolDefinition(TypedDict, total=False):
    name: str
    description: str
    parameters: MCPToolParameter
    admin_only: bool


class MCPToolExecutionRequest(TypedDict, total=False):
    tool_name: str
    arguments: dict[str, JSONValue]


class MCPToolExecutionResult(TypedDict, total=False):
    success: bool
    data: list[dict[str, JSONValue]]
    count: int
    message: str
    error: str


# Game Session Types
class GameSessionHiddenContext(TypedDict, total=False):
    current_scenario: str
    gm_notes: list[str]
    secret_information: dict[str, JSONValue]
    future_events: list[dict[str, JSONValue]]
    npc_motivations: dict[str, JSONValue]


class GameState(TypedDict, total=False):
    current_step: int
    player_positions: dict[str, JSONValue]
    active_challenges: list[dict[str, JSONValue]]
    environmental_conditions: dict[str, JSONValue]
    quest_progress: dict[str, JSONValue]


class WorldData(TypedDict, total=False):
    locations: dict[str, JSONValue]
    characters: dict[str, JSONValue]
    items: dict[str, JSONValue]
    lore: dict[str, JSONValue]
    relationships: dict[str, JSONValue]


class PlayerInventory(TypedDict, total=False):
    items: list[dict[str, JSONValue]]
    equipment: dict[str, JSONValue]
    currency: dict[str, JSONValue]
    special_items: list[dict[str, JSONValue]]


class PlayerStats(TypedDict, total=False):
    strength: int
    intelligence: int
    dexterity: int
    constitution: int
    wisdom: int
    charisma: int
    custom_stats: dict[str, JSONValue]


class PlayerAchievements(TypedDict, total=False):
    achievements: list[str]
    badges: list[str]
    titles: list[str]
    milestones: dict[str, JSONValue]


class ChoicesHistory(TypedDict, total=False):
    choices: dict[str, str]
    timestamps: dict[str, str]
    context: dict[str, str]


class Consequences(TypedDict, total=False):
    consequences: dict[str, list[JSONValue]]
    impacts: dict[str, JSONValue]


class CompletedSteps(TypedDict, total=False):
    step_ids: list[str]
    completion_times: dict[str, str]
    scores: dict[str, JSONValue]


class AvailableActions(TypedDict, total=False):
    actions: list[str]
    requirements: dict[str, JSONValue]
    costs: dict[str, JSONValue]


class PlayerMemory(TypedDict, total=False):
    known_locations: list[str]
    met_npcs: list[str]
    discovered_secrets: list[str]
    learned_skills: list[str]
    journal_entries: list[str]


class DiscoveredLocations(TypedDict, total=False):
    location_ids: list[str]
    discovery_times: dict[str, str]
    first_visit_rewards: dict[str, JSONValue]


class MetCharacters(TypedDict, total=False):
    character_ids: list[str]
    relationship_levels: dict[str, JSONValue]
    first_met_times: dict[str, str]


# Additional types from other imports
class EventMetadata(TypedDict, total=False):
    event_type: str
    attendance_count: int
    location: str
    organizer: str
    tags: list[str]


class FriendMetadata(TypedDict, total=False):
    friendship_status: str
    interaction_count: int
    last_interaction: str
    shared_memories: int


class MemoryMetadata(TypedDict, total=False):
    memory_type: str
    emotion: str
    category: str
    importance: int
    tags: list[str]


class NotificationMetadata(TypedDict, total=False):
    notification_type: str
    delivery_status: str
    priority: str
    channels: list[str]
    delivery_attempts: int


class MemoryData(TypedDict, total=False):
    id: int
    content: str
    memory_type: str
    user_id: int
    created_at: str
    updated_at: str


class GameSessionConfig(TypedDict, total=False):
    max_players: int
    difficulty_level: str
    auto_progress: bool
    timeout_minutes: int


class MCPUserContext(TypedDict, total=False):
    user_id: int
    session_id: str
    permissions: list[str]
    admin_only: bool
