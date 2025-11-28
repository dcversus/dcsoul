"""Type definitions for service functionality."""

from typing import TypedDict, Union


class VADEmotions(TypedDict):
    """VAD (Valence-Arousal-Dominance) emotions type definition."""

    valence: float
    arousal: float
    dominance: float


class EmotionalAnalysisResult(TypedDict, total=False):
    """Emotional analysis result type definition."""

    vad_scores: VADEmotions
    emotional_intensity: float
    emotion_label: str
    is_significant: bool
    memory_worthiness: bool
    analysis_timestamp: str


class MemoryAnalysisData(TypedDict, total=False):
    """Memory analysis data type definition."""

    message: str
    vad_scores: VADEmotions
    emotional_analysis: EmotionalAnalysisResult
    memory_worthiness: bool
    suggested_importance: int
    suggested_categories: list[str]
    created_by: int


class MemoryGraphPath(TypedDict, total=False):
    """Memory graph path type definition."""

    path_id: str
    source_memory_id: int
    target_memory_id: int
    path_type: str
    weight: float
    intermediate_nodes: list[int]
    total_weight: float


class MemoryLinkSuggestion(TypedDict, total=False):
    """Memory link suggestion type definition."""

    source_memory_id: int
    target_memory_id: int
    suggestion_type: str
    confidence: float
    reasoning: str
    suggested_strength: float


class MemoryUpdateData(TypedDict, total=False):
    """Memory update data type definition."""

    simple_content: Union[str, None]
    full_content: Union[str, None]
    importance: Union[int, None]
    emotion_valence: Union[float, None]
    emotion_arousal: Union[float, None]
    emotion_dominance: Union[float, None]
    emotion_label: Union[str, None]
    keywords: Union[list[str], None]
    tags: Union[list[str], None]
    context_temporal: Union[str, None]
    context_situational: Union[str, None]


class SerializedMemory(TypedDict, total=False):
    """Serialized memory data type definition."""

    id: int
    simple_content: str
    full_content: str
    importance: int
    emotion_valence: float
    emotion_arousal: float
    emotion_dominance: float
    emotion_label: str
    keywords: list[str]
    tags: list[str]
    context_temporal: str
    context_situational: str
    version: int
    parent_id: Union[int, None]
    evolution_triggers: Union[list[str], None]
    created_by: int
    created_at: str
    updated_at: Union[str, None]
