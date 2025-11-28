"""Context Optimizer Service for PRP-011.

Implements context window optimization for managing long documents and conversations,
including context compression, ranking, and personalization features."""

import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import (
    Literal,
    Optional,
    TypedDict,
    TypeVar,
    Union,
)

try:
    from typing import NotRequired
except ImportError:
    try:
        from typing_extensions import NotRequired
    except ImportError:
        # Fallback for older Python versions

        T = TypeVar("T")

        def NotRequired(tp: T) -> T:
            return tp


JSONValue = Union[
    str, int, float, bool, None, list["JSONValue"], dict[str, "JSONValue"]
]
JSONObject = dict[str, JSONValue]

logger = logging.getLogger(__name__)


# Type definitions
class ContextSection(TypedDict):
    """Represents a section of content with metadata."""

    content: str
    relevance_score: float
    token_count: int
    source_id: str
    metadata: JSONObject
    position: int
    is_truncated: bool


class ScoredContextSection(ContextSection):
    """Context section with final relevance score."""

    final_score: float


class OptimizedContext(TypedDict):
    """Represents optimized context with metadata."""

    sections: list[ContextSection]
    total_tokens: int
    compression_ratio: float
    preservation_score: float
    relevance_preserved: float
    optimization_strategy: str
    metadata: JSONObject


class UserPreferences(TypedDict):
    """User preferences for context optimization."""

    preferred_sources: NotRequired[list[str]]
    preferred_types: NotRequired[list[str]]
    preferences: NotRequired[JSONObject]


class ConversationMessage(TypedDict):
    """Represents a conversation message."""

    id: str
    content: str
    role: str
    timestamp: float


class ContextAnalyticsData(TypedDict):
    """Analytics data for context optimizations."""

    optimizations: int
    compression_ratio: float
    preservation_score: float
    optimizations_performed: list[JSONObject]


class ContextAnalytics(TypedDict):
    """Context optimization analytics."""

    total_optimizations: int
    average_compression_ratio: float
    average_preservation_score: float
    optimizations_performed: list[JSONObject]
    performance_metrics: JSONObject
    last_updated: float


ContextOptimizationStrategy = Literal[
    "truncate", "summarize", "compress", "rank", "cluster", "hybrid"
]


class ContextOptimizerConfig(TypedDict):
    """Configuration for context optimization."""

    max_tokens: int
    preserve_structure: NotRequired[bool]
    prioritize_relevance: NotRequired[bool]
    include_metadata: NotRequired[bool]
    compression_ratio: NotRequired[float]
    min_section_relevance: NotRequired[float]
    user_context_weight: NotRequired[float]
    conversation_history_limit: NotRequired[int]
    strategy: NotRequired[ContextOptimizationStrategy]


# Type alias for compression strategy functions
CompressionStrategyFunc = Callable[
    [list[ContextSection], int], Awaitable[list[ContextSection]]
]


class ContextRanker:
    """Service for ranking context sections by relevance."""

    def __init__(self) -> None:
        """Initialize context ranker."""
        self.ranking_factors: dict[str, float] = {
            "semantic_similarity": 0.4,
            "keyword_density": 0.2,
            "freshness": 0.15,
            "user_preference": 0.15,
            "position_importance": 0.1,
        }

    def rank_sections(
        self,
        sections: list[ContextSection],
        query: str,
        user_preferences: Optional[UserPreferences] = None,
    ) -> list[ScoredContextSection]:
        """Rank context sections by relevance."""
        query_terms = set(query.lower().split())
        scored_sections: list[ScoredContextSection] = []

        for section in sections:
            score = 0.0

            # Semantic similarity score (if available)
            semantic_score = section["relevance_score"]
            score += semantic_score * self.ranking_factors["semantic_similarity"]

            # Keyword density score
            content_lower = section["content"].lower()
            term_matches = sum(1 for term in query_terms if term in content_lower)
            keyword_density = term_matches / len(query_terms) if query_terms else 0
            score += keyword_density * self.ranking_factors["keyword_density"]

            # Freshness score (based on metadata)
            freshness_score = self._calculate_freshness_score(section)
            score += freshness_score * self.ranking_factors["freshness"]

            # User preference score
            preference_score = self._calculate_preference_score(
                section, user_preferences
            )
            score += preference_score * self.ranking_factors["user_preference"]

            # Position importance (earlier positions often more important)
            position_score = max(0, 1.0 - section["position"] * 0.1)
            score += position_score * self.ranking_factors["position_importance"]

            # Create scored section
            scored_section: ScoredContextSection = {
                **section,
                "final_score": score,
            }
            scored_sections.append(scored_section)

        # Sort by final score
        def get_final_score(section: ScoredContextSection) -> float:
            return float(section["final_score"])

        return sorted(scored_sections, key=get_final_score, reverse=True)

    def _calculate_freshness_score(self, section: ContextSection) -> float:
        """Calculate freshness score for a section."""
        metadata = section["metadata"]

        # Check if there's a timestamp in metadata
        if "created_at" in metadata:
            created_at = metadata["created_at"]
            if isinstance(created_at, (int, float)):
                age_hours = (time.time() - created_at) / 3600
                # Score decreases with age, max score for content < 1 hour old
                return max(0.0, 1.0 - age_hours / 24)

        # Default score
        return 0.5

    def _calculate_preference_score(
        self, section: ContextSection, user_preferences: Optional[UserPreferences]
    ) -> float:
        """Calculate user preference score for a section."""
        if not user_preferences:
            return 0.5

        score = 0.5
        metadata = section["metadata"]

        # Preferred sources
        if (
            "preferred_sources" in user_preferences
            and "source" in metadata
            and metadata["source"] in user_preferences["preferred_sources"]
        ):
            score += 0.3

        # Content type preferences
        if (
            "preferred_types" in user_preferences
            and "type" in metadata
            and metadata["type"] in user_preferences["preferred_types"]
        ):
            score += 0.2

        return min(1.0, score)


class ContextCompressor:
    """Service for compressing context to fit within token limits."""

    def __init__(self) -> None:
        """Initialize context compressor."""
        self.compression_strategies: dict[
            ContextOptimizationStrategy, CompressionStrategyFunc
        ] = {
            "truncate": self._truncate_sections,
            "summarize": self._summarize_sections,
            "compress": self._compress_sections,
            "rank": self._rank_and_select,
            "cluster": self._cluster_sections,
            "hybrid": self._hybrid_compression,
        }

    async def compress_context(
        self,
        sections: list[ContextSection],
        target_tokens: int,
        strategy: ContextOptimizationStrategy = "hybrid",
    ) -> list[ContextSection]:
        """Compress context sections to fit within target token limit."""
        current_tokens = sum(section["token_count"] for section in sections)

        if current_tokens <= target_tokens:
            return sections

        if strategy in self.compression_strategies:
            return await self.compression_strategies[strategy](sections, target_tokens)
        else:
            logger.warning(f"Unknown compression strategy: {strategy}, using hybrid")
            return await self._hybrid_compression(sections, target_tokens)

    async def _truncate_sections(
        self, sections: list[ContextSection], target_tokens: int
    ) -> list[ContextSection]:
        """Simple truncation strategy."""
        compressed_sections = []
        current_tokens = 0

        for section in sections:
            if current_tokens + section["token_count"] <= target_tokens:
                compressed_sections.append(section)
                current_tokens += section["token_count"]
            else:
                # Partially include the last section
                remaining_tokens = target_tokens - current_tokens
                if remaining_tokens > 50:  # Only include if meaningful amount remains
                    partial_content = self._truncate_content(
                        section["content"], remaining_tokens
                    )
                    partial_section = section.copy()
                    partial_section["content"] = partial_content
                    partial_section["token_count"] = remaining_tokens
                    partial_section["is_truncated"] = True
                    compressed_sections.append(partial_section)
                break

        return compressed_sections

    async def _summarize_sections(
        self, sections: list[ContextSection], target_tokens: int
    ) -> list[ContextSection]:
        """Summarization strategy (simplified)."""
        # For demonstration, we'll use a basic extractive summarization
        # In practice, this would use a proper summarization model

        # Rank sections by relevance score
        def get_relevance_score(section: ContextSection) -> float:
            return float(section["relevance_score"])

        prioritized_sections = sorted(sections, key=get_relevance_score, reverse=True)
        compressed_sections = []
        current_tokens = 0

        for section in prioritized_sections:
            # Create a summary by extracting key sentences
            summary = self._extract_key_sentences(section["content"], max_sentences=3)
            summary_tokens = self._estimate_tokens(summary)

            if current_tokens + summary_tokens <= target_tokens:
                summary_section = section.copy()
                summary_section["content"] = summary
                summary_section["token_count"] = summary_tokens
                summary_section["is_truncated"] = True
                updated_metadata = summary_section["metadata"].copy()
                updated_metadata["summary"] = True
                summary_section["metadata"] = updated_metadata
                compressed_sections.append(summary_section)
                current_tokens += summary_tokens

        return compressed_sections

    async def _compress_sections(
        self, sections: list[ContextSection], target_tokens: int
    ) -> list[ContextSection]:
        """Advanced compression strategy."""
        # Combine strategies based on content importance
        high_importance = [s for s in sections if s["relevance_score"] > 0.7]
        medium_importance = [s for s in sections if 0.4 <= s["relevance_score"] <= 0.7]

        compressed_sections = []
        current_tokens = 0

        # Include all high importance sections
        for section in high_importance:
            if current_tokens + section["token_count"] <= target_tokens:
                compressed_sections.append(section)
                current_tokens += section["token_count"]

        # Summarize medium importance sections
        for section in medium_importance:
            if current_tokens >= target_tokens:
                break
            summary = self._extract_key_sentences(section["content"], max_sentences=2)
            summary_tokens = self._estimate_tokens(summary)

            if current_tokens + summary_tokens <= target_tokens:
                summary_section = section.copy()
                summary_section["content"] = summary
                summary_section["token_count"] = summary_tokens
                summary_section["is_truncated"] = True
                compressed_sections.append(summary_section)
                current_tokens += summary_tokens

        return compressed_sections

    async def _rank_and_select(
        self, sections: list[ContextSection], target_tokens: int
    ) -> list[ContextSection]:
        """Rank and select strategy."""

        # Sort by relevance score and select top sections
        def get_relevance_score_rank(section: ContextSection) -> float:
            return float(section["relevance_score"])

        prioritized_sections = sorted(
            sections, key=get_relevance_score_rank, reverse=True
        )
        return await self._truncate_sections(prioritized_sections, target_tokens)

    async def _cluster_sections(
        self, sections: list[ContextSection], target_tokens: int
    ) -> list[ContextSection]:
        """Cluster-based compression strategy."""
        # Simple clustering based on content similarity
        # For demonstration, we'll group by source or type
        clusters: dict[str, list[ContextSection]] = {}

        for section in sections:
            metadata = section["metadata"]
            cluster_key = str(metadata.get("source", "unknown"))
            if cluster_key not in clusters:
                clusters[cluster_key] = []
            clusters[cluster_key].append(section)

        # Select best sections from each cluster
        selected_sections: list[ContextSection] = []
        for cluster_sections in clusters.values():
            # Sort by relevance within cluster
            def get_cluster_relevance_score(section: ContextSection) -> float:
                return float(section["relevance_score"])

            cluster_sections.sort(key=get_cluster_relevance_score, reverse=True)
            # Take top section from each cluster
            if cluster_sections:
                selected_sections.append(cluster_sections[0])

        # Sort all selected sections by overall relevance
        selected_sections.sort(key=lambda x: float(x["relevance_score"]), reverse=True)
        return await self._truncate_sections(selected_sections, target_tokens)

    async def _hybrid_compression(
        self, sections: list[ContextSection], target_tokens: int
    ) -> list[ContextSection]:
        """Hybrid compression combining multiple strategies."""
        # Use different strategies for different importance levels
        high_importance = [s for s in sections if s["relevance_score"] > 0.8]
        medium_importance = [s for s in sections if 0.5 <= s["relevance_score"] <= 0.8]
        low_importance = [s for s in sections if s["relevance_score"] < 0.5]

        compressed_sections = []
        current_tokens = 0

        # Keep high importance sections as-is
        for section in high_importance:
            if (
                current_tokens + section["token_count"] <= target_tokens * 0.6
            ):  # Reserve 60% for high importance
                compressed_sections.append(section)
                current_tokens += section["token_count"]

        # Summarize medium importance sections
        for section in medium_importance:
            if (
                current_tokens >= target_tokens * 0.85
            ):  # Reserve 25% for medium importance
                break
            summary = self._extract_key_sentences(section["content"], max_sentences=2)
            summary_tokens = self._estimate_tokens(summary)

            if current_tokens + summary_tokens <= target_tokens * 0.85:
                summary_section = section.copy()
                summary_section["content"] = summary
                summary_section["token_count"] = summary_tokens
                summary_section["is_truncated"] = True
                compressed_sections.append(summary_section)
                current_tokens += summary_tokens

        # Use clustering for low importance
        if current_tokens < target_tokens:
            remaining_tokens = target_tokens - current_tokens
            compressed_low = await self._cluster_sections(
                low_importance, remaining_tokens
            )
            compressed_sections.extend(compressed_low)

        return compressed_sections

    def _truncate_content(self, content: str, max_tokens: int) -> str:
        """Truncate content to fit within token limit."""
        # Simple character-based truncation (rough approximation)
        # In practice, this would use proper token counting
        chars_per_token = 4  # Rough estimate
        max_chars = max_tokens * chars_per_token

        if len(content) <= max_chars:
            return content

        # Find the nearest sentence boundary
        truncated = content[:max_chars]
        last_period = truncated.rfind(".")
        last_newline = truncated.rfind("\n")

        cut_point = max(last_period, last_newline)
        if cut_point > max_chars * 0.8:  # Ensure we don't cut too much
            return truncated[: cut_point + 1]

        return truncated + "..."

    def _extract_key_sentences(self, content: str, max_sentences: int = 3) -> str:
        """Extract key sentences from content."""
        sentences = re.split(r"[.!?]+", content)
        # Filter out empty strings and ensure we only have strings
        sentences = [s.strip() for s in sentences if isinstance(s, str) and s.strip()]

        # Simple heuristic: select longer sentences
        sentences.sort(key=len, reverse=True)
        return ". ".join(sentences[:max_sentences]) + "."

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count for text."""
        # Rough estimation: ~4 characters per token
        return max(1, len(text) // 4)


class ContextOptimizerService:
    """Service for optimizing context windows for long documents and conversations."""

    def __init__(self) -> None:
        """Initialize context optimizer service."""
        self.ranker = ContextRanker()
        self.compressor = ContextCompressor()
        self.analytics: ContextAnalyticsData = {
            "optimizations": 0,
            "compression_ratio": 0.0,
            "preservation_score": 1.0,
            "optimizations_performed": [],
        }

    async def optimize_context(
        self,
        sections: list[ContextSection],
        query: str,
        config: Optional[ContextOptimizerConfig] = None,
        user_preferences: Optional[UserPreferences] = None,
    ) -> OptimizedContext:
        """Optimize context for the given query and configuration."""
        start_time = time.time()

        # Use default config if none provided
        if config is None:
            config = {
                "max_tokens": 4000,
                "preserve_structure": True,
                "prioritize_relevance": True,
                "include_metadata": True,
                "compression_ratio": 0.7,
                "min_section_relevance": 0.1,
                "user_context_weight": 0.2,
                "conversation_history_limit": 5,
            }

        original_tokens = sum(section["token_count"] for section in sections)

        # Filter out low relevance sections
        if config.get("prioritize_relevance", True):
            min_relevance = config.get("min_section_relevance", 0.1)
            sections = [s for s in sections if s["relevance_score"] >= min_relevance]

        # Rank sections by relevance
        ranked_sections = self.ranker.rank_sections(sections, query, user_preferences)

        # Compress to fit within token limit
        max_tokens = config.get("max_tokens", 4000)
        strategy = config.get("strategy", "hybrid")

        # Convert ScoredContextSection to ContextSection
        sections_to_compress: list[ContextSection] = []
        for section in ranked_sections:
            context_section: ContextSection = {
                "content": section["content"],
                "relevance_score": section["relevance_score"],
                "token_count": section["token_count"],
                "source_id": section["source_id"],
                "metadata": section["metadata"],
                "position": section["position"],
                "is_truncated": section["is_truncated"],
            }
            sections_to_compress.append(context_section)

        compressed_sections = await self.compressor.compress_context(
            sections_to_compress,
            max_tokens,
            strategy,
        )

        # Calculate metrics
        final_tokens = sum(section["token_count"] for section in compressed_sections)
        compression_ratio = (
            final_tokens / original_tokens if original_tokens > 0 else 1.0
        )
        tokens_saved = original_tokens - final_tokens

        # Calculate preservation score (how much relevance was preserved)
        preservation_score = self._calculate_preservation_score(
            sections_to_compress, compressed_sections
        )

        # Update analytics
        optimization_time = time.time() - start_time
        self.analytics["optimizations"] += 1
        # Update compression ratio and preservation score
        self.analytics["compression_ratio"] = (
            self.analytics["compression_ratio"] * (self.analytics["optimizations"] - 1)
            + compression_ratio
        ) / self.analytics["optimizations"]
        self.analytics["preservation_score"] = (
            self.analytics["preservation_score"] * (self.analytics["optimizations"] - 1)
            + preservation_score
        ) / self.analytics["optimizations"]

        return {
            "sections": compressed_sections,
            "total_tokens": final_tokens,
            "compression_ratio": compression_ratio,
            "preservation_score": preservation_score,
            "relevance_preserved": self._calculate_relevance_preserved(
                sections_to_compress, compressed_sections
            ),
            "optimization_strategy": strategy,
            "metadata": {
                "original_tokens": original_tokens,
                "tokens_saved": tokens_saved,
                "optimization_time": optimization_time,
                "max_tokens": config.get("max_tokens", 4000),
                "strategy": config.get("strategy", "hybrid"),
            },
        }

    async def optimize_conversation_history(
        self, messages: list[ConversationMessage], max_tokens: int
    ) -> list[ConversationMessage]:
        """Optimize conversation history to fit within token limits."""
        # Convert messages to context sections
        sections = []
        for i, msg in enumerate(messages):
            content = msg["content"]
            if not content:
                continue

            section: ContextSection = {
                "content": content,
                "relevance_score": 1.0
                - (i * 0.1),  # More recent messages more relevant
                "token_count": len(content) // 4,  # Rough estimate
                "source_id": msg["id"],
                "metadata": {
                    "type": "conversation",
                    "role": msg["role"],
                    "timestamp": msg["timestamp"],
                    "position": i,
                },
                "position": i,
                "is_truncated": False,
            }
            sections.append(section)

        # Optimize sections
        config: ContextOptimizerConfig = {
            "max_tokens": max_tokens,
            "preserve_structure": True,
            "prioritize_relevance": True,
        }

        optimized = await self.optimize_context(sections, "", config)

        # Convert back to message format
        optimized_messages = []
        for section in optimized["sections"]:
            metadata = section["metadata"]
            role = metadata.get("role", "unknown")
            timestamp = metadata.get("timestamp", time.time())

            # Ensure proper types
            if isinstance(role, str):
                role_str = role
            else:
                role_str = str(role)

            if isinstance(timestamp, (int, float)):
                timestamp_float = float(timestamp)
            else:
                timestamp_float = time.time()

            optimized_msg: ConversationMessage = {
                "id": section["source_id"],
                "content": section["content"],
                "role": role_str,
                "timestamp": timestamp_float,
            }
            optimized_messages.append(optimized_msg)

        return optimized_messages

    def get_analytics(self) -> ContextAnalytics:
        """Get optimization analytics."""
        return {
            "total_optimizations": self.analytics["optimizations"],
            "average_compression_ratio": self.analytics["compression_ratio"],
            "average_preservation_score": self.analytics["preservation_score"],
            "optimizations_performed": self.analytics["optimizations_performed"],
            "performance_metrics": {
                "average_optimization_time": 0.0,  # Would track actual optimization times
                "tokens_saved_per_optimization": 0.0,  # Would calculate from actual savings
            },
            "last_updated": time.time(),
        }

    def reset_analytics(self) -> None:
        """Reset analytics counters."""
        self.analytics = {
            "optimizations": 0,
            "compression_ratio": 0.0,
            "preservation_score": 1.0,
            "optimizations_performed": [],
        }

    def _calculate_preservation_score(
        self, original: list[ContextSection], compressed: list[ContextSection]
    ) -> float:
        """Calculate how well the original content was preserved."""
        if not original:
            return 1.0

        original_content = " ".join(s["content"] for s in original)
        compressed_content = " ".join(s["content"] for s in compressed)

        # Simple similarity based on content overlap
        original_words = set(original_content.lower().split())
        compressed_words = set(compressed_content.lower().split())

        if not original_words:
            return 1.0

        overlap = len(original_words & compressed_words)
        preservation = overlap / len(original_words)

        return min(1.0, preservation)

    def _calculate_relevance_preserved(
        self, original: list[ContextSection], compressed: list[ContextSection]
    ) -> float:
        """Calculate how much relevance score was preserved."""
        if not original:
            return 1.0

        original_relevance = sum(s["relevance_score"] for s in original)
        compressed_relevance = sum(s["relevance_score"] for s in compressed)

        if original_relevance == 0:
            return 1.0

        return min(1.0, compressed_relevance / original_relevance)
