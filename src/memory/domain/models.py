"""Memory domain models with comprehensive typing.

This module defines the core domain models for the memory system,
providing a rich set of typed models that represent the structure
and relationships of memories, categories, and associated metadata.

All models use strict Union types instead of TypedDict for better type safety.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Union

from src.core.types.shared_types import MemoryID, UserID

# Type aliases for complex types
FacetValue = Union[str, int, float, bool, list[str], dict[str, "FacetValue"]]
AccessPattern = dict[
    str, Union[str, int, float, bool, list[Union[str, int]], dict[str, Union[str, int]]]
]


# Enums for memory classification and states
class MemoryCategory(Enum):
    """Memory category enumeration."""

    PERSON = "person"
    EVENT = "event"
    EMOTION = "emotion"
    INTEREST = "interest"
    FACT = "fact"
    SKILL = "skill"
    GOAL = "goal"
    PROBLEM = "problem"
    LOCATION = "location"
    RELATIONSHIP = "relationship"
    DECISION = "decision"
    QUESTION = "question"
    CONFLICT = "conflict"
    ACHIEVEMENT = "achievement"
    HABIT = "habit"
    DREAM = "dream"
    IDEA = "idea"
    CONVERSATION = "conversation"
    EXPERIENCE = "experience"
    KNOWLEDGE = "knowledge"
    OTHER = "other"


class MemoryImportance(Enum):
    """Memory importance levels."""

    MINIMAL = 100
    LOW = 300
    MEDIUM = 500
    HIGH = 700
    CRITICAL = 900


class MemoryStatus(Enum):
    """Memory status enumeration."""

    ACTIVE = "active"
    ARCHIVED = "archived"
    HIDDEN = "hidden"
    DELETED = "deleted"
    PROCESSING = "processing"


class EmotionalValence(Enum):
    """Emotional valence (positive/negative dimension)."""

    VERY_NEGATIVE = -1.0
    NEGATIVE = -0.5
    NEUTRAL = 0.0
    POSITIVE = 0.5
    VERY_POSITIVE = 1.0


class MemoryRelationType(Enum):
    """Types of relationships between memories."""

    SEQUENCE = "sequence"  # Sequential relationship (A happened after B)
    CAUSE = "cause"  # Causal relationship (A caused B)
    CONTRAST = "contrast"  # Contrasting relationship (A vs B)
    SIMILARITY = "similarity"  # Similar memories
    CONTEXT = "context"  # Same context/situation
    EMOTION = "emotion"  # Emotional connection
    REFERENCE = "reference"  # One memory references another
    ELABORATION = "elaboration"  # One memory elaborates on another
    CORRECTION = "correction"  # One memory corrects another
    RELATED = "related"  # General relatedness


# Core domain models
@dataclass
class MemoryCoordinates:
    """Spatial/temporal coordinates for memory context."""

    location: Union[str, None] = None
    latitude: Union[float, None] = None
    longitude: Union[float, None] = None
    timestamp: Union[datetime, None] = None
    duration: Union[int, None] = None  # in seconds
    timezone: Union[str, None] = None


@dataclass
class EmotionalData:
    """Emotional information associated with a memory."""

    valence: EmotionalValence = EmotionalValence.NEUTRAL
    arousal: float = 0.5  # 0.0 (calm) to 1.0 (excited)
    dominance: float = 0.5  # 0.0 (submissive) to 1.0 (dominant)
    primary_emotion: Union[str, None] = None
    secondary_emotions: list[str] = field(default_factory=list)
    intensity: float = 0.5  # 0.0 to 1.0


@dataclass
class MemoryMetadata:
    """Rich metadata for memory entries."""

    source: Union[str, None] = None  # Source of memory (user input, import, etc.)
    extraction_method: Union[str, None] = None
    confidence_score: float = 1.0
    verification_status: str = "unverified"  # unverified, verified, disputed
    last_accessed: Union[datetime, None] = None
    access_count: int = 0
    access_frequency: float = 0.0  # accesses per day
    decay_rate: float = 0.0  # memory decay rate
    reinforcement_history: list[datetime] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    external_references: list[str] = field(default_factory=list)
    privacy_level: str = "private"  # private, shared, public
    language: Union[str, None] = None
    sentiment_score: Union[float, None] = None
    complexity_score: float = 0.5  # 0.0 to 1.0


@dataclass
class MemoryContext:
    """Contextual information for memory."""

    temporal_context: Union[str, None] = None
    situational_context: Union[str, None] = None
    social_context: Union[str, None] = None
    environmental_context: Union[str, None] = None
    participants: list[int] = field(default_factory=list)
    related_entities: list[str] = field(default_factory=list)
    weather: Union[str, None] = None
    mood_at_creation: Union[str, None] = None
    significance_factors: list[str] = field(default_factory=list)


@dataclass
class MemoryEmbedding:
    """Vector embedding for semantic search."""

    vector: list[float] = field(default_factory=list)
    model_name: Union[str, None] = None
    dimensions: int = 0
    embedding_date: Union[datetime, None] = None
    embedding_version: str = "1.0"
    similarity_threshold: float = 0.7


@dataclass
class MemoryRelation:
    """Relationship between two memories."""

    id: Union[int, None] = None
    from_memory_id: MemoryID = 0
    to_memory_id: MemoryID = 0
    relation_type: MemoryRelationType = MemoryRelationType.RELATED
    strength: float = 0.5  # 0.0 to 1.0
    confidence: float = 0.5  # 0.0 to 1.0
    context: Union[str, None] = None
    created_at: datetime = field(default_factory=lambda: datetime.now())
    created_by: Union[UserID, None] = None
    verified: bool = False
    bidirectional: bool = True
    metadata: dict[str, Union[str, int, float, bool]] = field(default_factory=dict)


@dataclass
class MemoryVersion:
    """Version information for memory tracking."""

    id: Union[int, None] = None
    memory_id: MemoryID = 0
    version: int = 1
    parent_version: Union[int, None] = None
    change_type: str = "creation"  # creation, update, deletion, merge
    change_description: Union[str, None] = None
    previous_content: Union[str, None] = None
    new_content: Union[str, None] = None
    changed_fields: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now())
    created_by: Union[UserID, None] = None
    auto_generated: bool = False
    checksum: Union[str, None] = None


@dataclass
class Memory:
    """Core memory domain model."""

    id: Union[MemoryID, None] = None
    simple_content: str = ""
    full_content: str = ""
    importance: MemoryImportance = MemoryImportance.MEDIUM
    version: int = 1
    parent_id: Union[MemoryID, None] = None
    created_by: UserID = 0
    created_at: datetime = field(default_factory=lambda: datetime.now())
    updated_at: Union[datetime, None] = None
    last_accessed: Union[datetime, None] = None
    access_count: int = 0
    status: MemoryStatus = MemoryStatus.ACTIVE

    # Emotional and contextual data
    emotional_data: Union[EmotionalData, None] = None
    coordinates: Union[MemoryCoordinates, None] = None
    context: Union[MemoryContext, None] = None
    metadata: MemoryMetadata = field(default_factory=MemoryMetadata)
    embedding: Union[MemoryEmbedding, None] = None

    # Categorization and relationships
    category_ids: list[int] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)

    # Relationships (lazy loaded)
    relations_from: list[MemoryRelation] = field(default_factory=list)
    relations_to: list[MemoryRelation] = field(default_factory=list)
    versions: list[MemoryVersion] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Post-initialization processing."""
        if self.emotional_data is None:
            self.emotional_data = EmotionalData()
        if self.coordinates is None:
            self.coordinates = MemoryCoordinates()
        if self.context is None:
            self.context = MemoryContext()
        if self.embedding is None:
            self.embedding = MemoryEmbedding()

    def get_effective_importance(self) -> int:
        """Calculate effective importance considering access patterns."""
        base_importance = self.importance.value

        # Boost importance based on access frequency
        access_boost = min(100, self.access_count * 10)

        # Decay importance over time if not accessed
        if self.last_accessed:
            days_since_access = (datetime.utcnow() - self.last_accessed).days
            decay_penalty = min(200, days_since_access * 5)
        else:
            decay_penalty = 100

        return max(100, min(900, base_importance + access_boost - decay_penalty))

    def is_recent(self, days: int = 7) -> bool:
        """Check if memory is recent."""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        return self.created_at >= cutoff_date

    def add_access(self) -> None:
        """Record memory access."""
        self.last_accessed = datetime.utcnow()
        self.access_count += 1
        if self.metadata:
            self.metadata.access_count = self.access_count
            self.metadata.last_accessed = self.last_accessed

    def get_summary(self, max_length: int = 100) -> str:
        """Get a summary of the memory content."""
        if len(self.simple_content) <= max_length:
            return self.simple_content
        return self.simple_content[: max_length - 3] + "..."

    def has_emotional_content(self) -> bool:
        """Check if memory has significant emotional content."""
        if not self.emotional_data:
            return False
        return (
            self.emotional_data.valence != EmotionalValence.NEUTRAL
            or self.emotional_data.arousal != 0.5
            or self.emotional_data.intensity > 0.6
        )

    def get_primary_categories(self) -> list[int]:
        """Get primary category IDs."""
        return self.category_ids[:3] if self.category_ids else []

    def is_archived(self) -> bool:
        """Check if memory is archived."""
        return self.status == MemoryStatus.ARCHIVED

    def archive(self) -> None:
        """Archive the memory."""
        self.status = MemoryStatus.ARCHIVED
        self.updated_at = datetime.utcnow()

    def restore(self) -> None:
        """Restore from archive."""
        self.status = MemoryStatus.ACTIVE
        self.updated_at = datetime.utcnow()


@dataclass
class Category:
    """Memory category domain model."""

    id: Union[int, None] = None
    name: str = ""
    description: Union[str, None] = None
    parent_id: Union[int, None] = None
    color: Union[str, None] = None
    icon: Union[str, None] = None
    is_system: bool = False
    is_active: bool = True
    sort_order: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now())
    updated_at: Union[datetime, None] = None

    # Category statistics
    memory_count: int = 0
    total_importance: int = 0
    average_importance: float = 0.0
    last_used: Union[datetime, None] = None

    def get_full_path(
        self, parent_categories: Union[dict[int, "Category"], None] = None
    ) -> str:
        """Get full category path including parent categories."""
        if not parent_categories or self.parent_id is None:
            return self.name

        path_parts = []
        current_id = self.id
        while current_id is not None:
            if current_id in parent_categories:
                category = parent_categories[current_id]
                path_parts.append(category.name)
                current_id = category.parent_id
            else:
                break

        return " > ".join(reversed(path_parts))


@dataclass
class MemorySearchCriteria:
    """Criteria for memory searching."""

    query: Union[str, None] = None
    user_id: Union[UserID, None] = None
    category_ids: Union[list[int], None] = None
    importance_min: Union[int, None] = None
    importance_max: Union[int, None] = None
    emotional_valence: Union[EmotionalValence, None] = None
    date_from: Union[datetime, None] = None
    date_to: Union[datetime, None] = None
    tags: Union[list[str], None] = None
    keywords: Union[list[str], None] = None
    status: Union[MemoryStatus, None] = None
    has_embedding: Union[bool, None] = None
    min_access_count: Union[int, None] = None
    created_by: Union[UserID, None] = None
    limit: int = 50
    offset: int = 0
    sort_by: str = "created_at"  # created_at, updated_at, importance, access_count
    sort_order: str = "desc"  # asc, desc
    semantic_search: bool = False
    similarity_threshold: float = 0.7


@dataclass
class MemorySearchResult:
    """Result of memory search operation."""

    memories: list[Memory]
    total_count: int
    query_time_ms: int
    has_more: bool
    search_criteria: MemorySearchCriteria
    facets: Union[dict[str, FacetValue], None] = None
    suggestions: Union[list[str], None] = None


@dataclass
class MemoryAnalytics:
    """Analytics data for memory usage."""

    total_memories: int
    memories_by_category: dict[str, int]
    memories_by_importance: dict[str, int]
    memories_by_status: dict[str, int]
    average_importance: float
    most_accessed_memories: list[tuple[MemoryID, int]]
    recently_created_memories: list[Memory]
    emotional_distribution: dict[str, int]
    access_patterns: AccessPattern
    growth_metrics: dict[str, Union[int, float, str]]
    user_engagement: dict[str, Union[int, float, str]]


@dataclass
class MemoryImportTask:
    """Task for importing memories from external sources."""

    id: Union[str, None] = None
    source_type: str = ""  # json, csv, evernote, etc.
    source_path: Union[str, None] = None
    user_id: UserID = 0
    status: str = "pending"  # pending, processing, completed, failed
    progress: float = 0.0  # 0.0 to 1.0
    total_items: int = 0
    processed_items: int = 0
    failed_items: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now())
    started_at: Union[datetime, None] = None
    completed_at: Union[datetime, None] = None
    error_message: Union[str, None] = None
    import_options: dict[str, Union[str, int, float, bool]] = field(
        default_factory=dict
    )
    results: dict[
        str, Union[str, int, float, bool, list[dict[str, Union[str, int]]]]
    ] = field(default_factory=dict)


# Factory functions and utilities
def create_memory(
    simple_content: str,
    full_content: Union[str, None] = None,
    importance: MemoryImportance = MemoryImportance.MEDIUM,
    user_id: UserID = 0,
    category_ids: Union[list[int], None] = None,
    **kwargs: Any,
) -> Memory:
    """
    Factory function to create a new memory with sensible defaults.

    Args:
        simple_content: Brief summary of the memory
        full_content: Complete memory content
        importance: Memory importance level
        user_id: User ID who created the memory
        category_ids: List of category IDs
        **kwargs: Additional memory attributes

    Returns:
        New Memory instance
    """
    return Memory(
        simple_content=simple_content,
        full_content=full_content or simple_content,
        importance=importance,
        created_by=user_id,
        category_ids=category_ids or [],
        **kwargs,
    )


def create_category(
    name: str,
    description: Union[str, None] = None,
    parent_id: Union[int, None] = None,
    **kwargs: Any,
) -> Category:
    """
    Factory function to create a new category.

    Args:
        name: Category name
        description: Category description
        parent_id: Parent category ID
        **kwargs: Additional category attributes

    Returns:
        New Category instance
    """
    return Category(name=name, description=description, parent_id=parent_id, **kwargs)


def create_memory_relation(
    from_memory_id: MemoryID,
    to_memory_id: MemoryID,
    relation_type: MemoryRelationType = MemoryRelationType.RELATED,
    strength: float = 0.5,
    **kwargs: Any,
) -> MemoryRelation:
    """
    Factory function to create a memory relation.

    Args:
        from_memory_id: Source memory ID
        to_memory_id: Target memory ID
        relation_type: Type of relationship
        strength: Relationship strength (0.0 to 1.0)
        **kwargs: Additional relation attributes

    Returns:
        New MemoryRelation instance
    """
    return MemoryRelation(
        from_memory_id=from_memory_id,
        to_memory_id=to_memory_id,
        relation_type=relation_type,
        strength=max(0.0, min(1.0, strength)),
        **kwargs,
    )


# Validation functions
def validate_memory(memory: Memory) -> list[str]:
    """
    Validate a memory instance.

    Args:
        memory: Memory to validate

    Returns:
        List of validation error messages
    """
    errors = []

    if not memory.simple_content or not memory.simple_content.strip():
        errors.append("Simple content cannot be empty")

    if len(memory.simple_content) > 200:
        errors.append("Simple content cannot exceed 200 characters")

    if not memory.full_content or not memory.full_content.strip():
        errors.append("Full content cannot be empty")

    if memory.importance not in MemoryImportance:
        errors.append("Invalid importance level")

    if memory.created_by < 0:
        errors.append("Invalid user ID")

    if memory.version < 1:
        errors.append("Version must be at least 1")

    return errors


def validate_category(category: Category) -> list[str]:
    """
    Validate a category instance.

    Args:
        category: Category to validate

    Returns:
        List of validation error messages
    """
    errors = []

    if not category.name or not category.name.strip():
        errors.append("Category name cannot be empty")

    if len(category.name) > 100:
        errors.append("Category name cannot exceed 100 characters")

    if category.sort_order < 0:
        errors.append("Sort order cannot be negative")

    return errors


# Utility functions
def calculate_memory_similarity(memory1: Memory, memory2: Memory) -> float:
    """
    Calculate similarity score between two memories.

    Args:
        memory1: First memory
        memory2: Second memory

    Returns:
        Similarity score between 0.0 and 1.0
    """
    similarity = 0.0

    # Content similarity (simple text comparison)
    content_similarity = 0.0
    if memory1.simple_content and memory2.simple_content:
        words1 = set(memory1.simple_content.lower().split())
        words2 = set(memory2.simple_content.lower().split())
        if words1 and words2:
            intersection = len(words1.intersection(words2))
            union = len(words1.union(words2))
            content_similarity = intersection / union if union > 0 else 0.0

    similarity += content_similarity * 0.4

    # Category similarity
    category_similarity = 0.0
    if memory1.category_ids and memory2.category_ids:
        common_categories = set(memory1.category_ids).intersection(
            set(memory2.category_ids)
        )
        all_categories = set(memory1.category_ids).union(set(memory2.category_ids))
        if all_categories:
            category_similarity = len(common_categories) / len(all_categories)

    similarity += category_similarity * 0.3

    # Tag similarity
    tag_similarity = 0.0
    if memory1.tags and memory2.tags:
        common_tags = set(memory1.tags).intersection(set(memory2.tags))
        all_tags = set(memory1.tags).union(set(memory2.tags))
        if all_tags:
            tag_similarity = len(common_tags) / len(all_tags)

    similarity += tag_similarity * 0.2

    # Temporal similarity
    temporal_similarity = 0.0
    if memory1.created_at and memory2.created_at:
        time_diff = abs((memory1.created_at - memory2.created_at).total_seconds())
        # Convert to similarity (closer in time = higher similarity)
        temporal_similarity = max(
            0.0, 1.0 - (time_diff / (30 * 24 * 3600))
        )  # Decay over 30 days

    similarity += temporal_similarity * 0.1

    return min(1.0, similarity)


def get_memory_statistics(memories: list[Memory]) -> dict[str, Any]:
    """
    Calculate statistics for a list of memories.

    Args:
        memories: List of memories to analyze

    Returns:
        Dictionary with memory statistics
    """
    if not memories:
        return {
            "total_count": 0,
            "average_importance": 0.0,
            "categories": {},
            "status_distribution": {},
            "emotional_distribution": {},
            "access_stats": {"total_accesses": 0, "average_accesses": 0.0},
        }

    total_count = len(memories)
    total_importance = sum(m.importance.value for m in memories)
    total_accesses = sum(m.access_count for m in memories)

    # Category distribution
    categories: dict[int, int] = {}
    for memory in memories:
        for category_id in memory.category_ids:
            categories[category_id] = categories.get(category_id, 0) + 1

    # Status distribution
    status_distribution: dict[str, int] = {}
    for memory in memories:
        status = memory.status.value
        status_distribution[status] = status_distribution.get(status, 0) + 1

    # Emotional distribution
    emotional_distribution: dict[str, int] = {}
    for memory in memories:
        if (
            memory.emotional_data
            and memory.emotional_data.valence != EmotionalValence.NEUTRAL
        ):
            emotion = memory.emotional_data.valence.name
            emotional_distribution[emotion] = emotional_distribution.get(emotion, 0) + 1

    return {
        "total_count": total_count,
        "average_importance": total_importance / total_count,
        "categories": categories,
        "status_distribution": status_distribution,
        "emotional_distribution": emotional_distribution,
        "access_stats": {
            "total_accesses": total_accesses,
            "average_accesses": total_accesses / total_count,
        },
    }
