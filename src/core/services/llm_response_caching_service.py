import hashlib
import json
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional, TypedDict, Union, cast

from src.core.services.advanced_caching_service import (
    AdvancedCachingService,
    CacheContentType,
)
from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import RedisService

"""
Intelligent LLM Response Caching Service

This service provides advanced caching capabilities specifically for LLM responses
including:
- Semantic similarity detection for cache hits
- Context-aware caching strategies
- Response quality-based caching
- Intelligent cache invalidation
- Dynamic TTL based on response characteristics
- Performance optimization for LLM interactions
"""


class ResponseQuality(Enum):
    """LLM response quality levels."""

    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"


class QueryComplexity(Enum):
    """Query complexity levels."""

    SIMPLE = "simple"  # Basic questions, factual recall
    MODERATE = "moderate"  # Analysis, comparison, reasoning
    COMPLEX = "complex"  # Multi-step reasoning, synthesis
    CREATIVE = "creative"  # Content generation, brainstorming


class CacheEntryMetadataDict(TypedDict):
    """TypedDict for cache entry metadata."""

    query_hash: str
    response_length: int
    response_quality: str
    query_complexity: str
    context_tokens: int
    model_name: str
    timestamp: float
    access_count: int
    last_accessed: Optional[float]
    user_feedback_score: Optional[float]
    semantic_similarity_threshold: float


class CachePerformanceAnalysis(TypedDict):
    """TypedDict for cache performance analysis."""

    cache_statistics: dict[str, JSONValue]
    hit_rate_percent: float
    semantic_hit_rate_percent: float
    redis_metrics: dict[str, JSONValue]
    quality_distribution_percent: dict[str, float]
    complexity_distribution_percent: dict[str, float]
    recommendations: list[str]


class CacheOptimizationRecommendation(TypedDict):
    """TypedDict for cache optimization recommendation."""

    type: str
    current: Union[str, float, int]
    recommended: Union[str, float, int]
    reason: str


class CacheOptimizationAnalysis(TypedDict):
    """TypedDict for cache optimization analysis."""

    current_config: dict[str, Union[bool, float, int, str]]
    optimizations: list[CacheOptimizationRecommendation]
    performance_analysis: CachePerformanceAnalysis


@dataclass
class CacheEntryMetadata:
    """Metadata for cached LLM responses."""

    query_hash: str
    response_length: int
    response_quality: ResponseQuality
    query_complexity: QueryComplexity
    context_tokens: int
    model_name: str
    timestamp: float
    access_count: int = 0
    last_accessed: Optional[float] = None
    user_feedback_score: Optional[float] = None
    semantic_similarity_threshold: float = 0.85


@dataclass
class LLMCacheConfig:
    """Configuration for LLM response caching."""

    enable_semantic_caching: bool = True
    enable_context_caching: bool = True
    min_response_quality: ResponseQuality = ResponseQuality.FAIR
    max_cache_size_mb: int = 512
    semantic_similarity_threshold: float = 0.85
    ttl_by_quality: Optional[dict[ResponseQuality, int]] = None
    ttl_by_complexity: Optional[dict[QueryComplexity, int]] = None

    def __post_init__(self) -> None:
        """Initialize default TTL values."""
        if self.ttl_by_quality is None:
            self.ttl_by_quality = {
                ResponseQuality.EXCELLENT: 7200,  # 2 hours
                ResponseQuality.GOOD: 3600,  # 1 hour
                ResponseQuality.FAIR: 1800,  # 30 minutes
                ResponseQuality.POOR: 300,  # 5 minutes
            }

        if self.ttl_by_complexity is None:
            self.ttl_by_complexity = {
                QueryComplexity.SIMPLE: 3600,  # 1 hour
                QueryComplexity.MODERATE: 1800,  # 30 minutes
                QueryComplexity.COMPLEX: 900,  # 15 minutes
                QueryComplexity.CREATIVE: 2700,  # 45 minutes
            }


class LLMResponseCachingService:
    """Intelligent LLM response caching service."""

    def __init__(self, redis_service: RedisService, config: LLMCacheConfig) -> None:
        """Initialize LLM response caching service.

        Args:
            redis_service: Redis service instance
            config: Caching configuration
        """
        self.redis_service = redis_service
        self.caching_service = AdvancedCachingService(redis_service)
        self.config = config
        self.cache_stats: dict[str, JSONValue] = {
            "hits": 0,
            "misses": 0,
            "semantic_hits": 0,
            "total_queries": 0,
            "quality_distributions": {quality.value: 0 for quality in ResponseQuality},
            "complexity_distributions": {
                complexity.value: 0 for complexity in QueryComplexity
            },
        }

    async def get_cached_response(
        self,
        query: str,
        context: Optional[dict] = None,
        model_name: str = "gpt-4o-mini",
        user_id: Optional[str] = None,
    ) -> Optional[str]:
        """Get cached response with semantic similarity matching.

        Args:
            query: User query
            context: Union context for the query
            model_name: LLM model name
            user_id: Union user ID for personalization

        Returns:
            Cached response or None
        """
        total_queries = cast("int", self.cache_stats["total_queries"])
        self.cache_stats["total_queries"] = total_queries + 1

        # Try exact match first
        exact_response = await self._get_exact_match(
            query, context, model_name, user_id
        )
        if exact_response:
            hits = cast("int", self.cache_stats["hits"])
            self.cache_stats["hits"] = hits + 1
            return exact_response

        # Try semantic similarity match if enabled
        if self.config.enable_semantic_caching:
            semantic_response = await self._get_semantic_match(
                query, context, model_name, user_id
            )
            if semantic_response:
                semantic_hits = cast("int", self.cache_stats["semantic_hits"])
                self.cache_stats["semantic_hits"] = semantic_hits + 1
                return semantic_response

        misses = cast("int", self.cache_stats["misses"])
        self.cache_stats["misses"] = misses + 1
        return None

    async def cache_response(
        self,
        query: str,
        response: str,
        context: Optional[dict] = None,
        model_name: str = "gpt-4o-mini",
        quality: ResponseQuality = ResponseQuality.GOOD,
        complexity: QueryComplexity = QueryComplexity.MODERATE,
        user_id: Optional[str] = None,
        tokens_used: int = 0,
    ) -> bool:
        """Cache LLM response with intelligent metadata.

        Args:
            query: User query
            response: LLM response
            context: Union context for the query
            model_name: LLM model name
            quality: Response quality
            complexity: Query complexity
            user_id: Union user ID
            tokens_used: Number of tokens used

        Returns:
            True if cached successfully
        """
        # Don't cache poor quality responses if minimum quality is higher
        if (
            self.config.min_response_quality != ResponseQuality.POOR
            and quality == ResponseQuality.POOR
        ):
            return False

        # Generate cache keys
        query_hash = self._generate_query_hash(query, context, user_id)
        semantic_key = self._generate_semantic_key(query, model_name, user_id)

        # Create metadata
        metadata = CacheEntryMetadata(
            query_hash=query_hash,
            response_length=len(response),
            response_quality=quality,
            query_complexity=complexity,
            context_tokens=tokens_used,
            model_name=model_name,
            timestamp=time.time(),
            last_accessed=time.time(),
        )

        # Determine optimal TTL
        ttl = self._calculate_optimal_ttl(quality, complexity, response)

        # Cache with semantic key for similarity matching
        if self.config.enable_semantic_caching:
            # Convert metadata dict to JSON-serializable format
            metadata_dict = {
                "query_hash": metadata.query_hash,
                "response_length": metadata.response_length,
                "response_quality": metadata.response_quality.value,
                "query_complexity": metadata.query_complexity.value,
                "context_tokens": metadata.context_tokens,
                "model_name": metadata.model_name,
                "timestamp": metadata.timestamp,
                "access_count": metadata.access_count,
                "last_accessed": metadata.last_accessed,
                "user_feedback_score": metadata.user_feedback_score,
                "semantic_similarity_threshold": metadata.semantic_similarity_threshold,
            }

            semantic_cache_data = json.dumps(
                {
                    "query": query,
                    "response": response,
                    "metadata": metadata_dict,
                    "context_hash": self._generate_context_hash(context)
                    if context
                    else None,
                }
            )

            semantic_config = self.caching_service.create_cache_config(
                CacheContentType.GENERAL,
                "llm_semantic",
                tags=["llm", "semantic", model_name],
                custom_ttl=ttl,
            )

            await self.caching_service.set_with_config(
                semantic_key, semantic_cache_data, semantic_config
            )

        # Cache with exact key for precise matching
        exact_cache_data = json.dumps(
            {
                "response": response,
                "metadata": {
                    "query_hash": metadata.query_hash,
                    "response_length": metadata.response_length,
                    "response_quality": metadata.response_quality.value,
                    "query_complexity": metadata.query_complexity.value,
                    "context_tokens": metadata.context_tokens,
                    "model_name": metadata.model_name,
                    "timestamp": metadata.timestamp,
                    "access_count": metadata.access_count,
                    "last_accessed": metadata.last_accessed,
                    "user_feedback_score": metadata.user_feedback_score,
                    "semantic_similarity_threshold": (
                        metadata.semantic_similarity_threshold
                    ),
                },
            }
        )

        exact_config = self.caching_service.create_cache_config(
            CacheContentType.GENERAL,
            "llm_exact",
            tags=["llm", "exact", model_name],
            custom_ttl=ttl,
        )

        exact_key = self._generate_exact_key(query, context, model_name, user_id)
        success = await self.caching_service.set_with_config(
            exact_key, exact_cache_data, exact_config
        )

        if success:
            # Update statistics
            quality_distributions = cast(
                "dict[str, int]", self.cache_stats["quality_distributions"]
            )
            complexity_distributions = cast(
                "dict[str, int]", self.cache_stats["complexity_distributions"]
            )

            quality_distributions[quality.value] += 1
            complexity_distributions[complexity.value] += 1

            self.cache_stats["quality_distributions"] = cast(
                "JSONValue", quality_distributions
            )
            self.cache_stats["complexity_distributions"] = cast(
                "JSONValue", complexity_distributions
            )

        return success

    async def invalidate_user_cache(self, user_id: str) -> int:
        """Invalidate all cache entries for a specific user.

        Args:
            user_id: User ID to invalidate cache for

        Returns:
            Number of cache entries invalidated
        """
        tags = [f"user_{user_id}"]
        return await self.caching_service.invalidate_by_tags(tags)

    async def invalidate_model_cache(self, model_name: str) -> int:
        """Invalidate all cache entries for a specific model.

        Args:
            model_name: Model name to invalidate cache for

        Returns:
            Number of cache entries invalidated
        """
        tags = [model_name]
        return await self.caching_service.invalidate_by_tags(tags)

    async def analyze_cache_performance(self) -> CachePerformanceAnalysis:
        """Analyze cache performance and provide insights.

        Returns:
            Cache performance analysis
        """
        total_requests = cast("int", self.cache_stats.get("total_queries", 0))
        hits = cast("int", self.cache_stats.get("hits", 0))
        semantic_hits = cast("int", self.cache_stats.get("semantic_hits", 0))

        hit_rate = (hits + semantic_hits) / max(1, total_requests) * 100
        semantic_hit_rate = semantic_hits / max(1, total_requests) * 100

        # Get Redis metrics
        redis_metrics = await self.caching_service.get_cache_efficiency_metrics()

        # Analyze quality distribution
        quality_distributions = cast(
            "dict[str, int]", self.cache_stats.get("quality_distributions", {})
        )
        total_cached = sum(quality_distributions.values())
        quality_distribution = {
            quality: (count / max(1, total_cached) * 100)
            for quality, count in quality_distributions.items()
        }

        # Analyze complexity distribution
        complexity_distributions = cast(
            "dict[str, int]", self.cache_stats.get("complexity_distributions", {})
        )
        complexity_distribution = {
            complexity: (count / max(1, total_cached) * 100)
            for complexity, count in complexity_distributions.items()
        }

        return {
            "cache_statistics": self.cache_stats.copy(),
            "hit_rate_percent": round(hit_rate, 2),
            "semantic_hit_rate_percent": round(semantic_hit_rate, 2),
            "redis_metrics": cast("dict[str, JSONValue]", redis_metrics),
            "quality_distribution_percent": quality_distribution,
            "complexity_distribution_percent": complexity_distribution,
            "recommendations": self._generate_cache_recommendations(
                hit_rate, semantic_hit_rate
            ),
        }

    async def optimize_cache_settings(self) -> CacheOptimizationAnalysis:
        """Optimize cache settings based on performance analysis.

        Returns:
            Optimization recommendations
        """
        analysis = await self.analyze_cache_performance()
        optimizations: list[CacheOptimizationRecommendation] = []

        # Semantic caching optimization
        if (
            analysis["semantic_hit_rate_percent"] < 10
            and self.config.enable_semantic_caching
        ):
            optimizations.append(
                {
                    "type": "semantic_threshold",
                    "current": self.config.semantic_similarity_threshold,
                    "recommended": self.config.semantic_similarity_threshold * 0.9,
                    "reason": "Low semantic hit rate suggests threshold is too high",
                }
            )

        # Quality-based TTL optimization
        poor_percentage = analysis["quality_distribution_percent"].get("poor", 0)
        if poor_percentage > 20:
            optimizations.append(
                {
                    "type": "minimum_quality",
                    "current": self.config.min_response_quality.value,
                    "recommended": ResponseQuality.GOOD.value,
                    "reason": "High percentage of poor quality responses being cached",
                }
            )

        # Cache size optimization - safely check redis_metrics
        redis_metrics = analysis["redis_metrics"]
        memory_usage = redis_metrics.get("memory_usage_bytes")
        if (
            isinstance(memory_usage, (int, float))
            and memory_usage > self.config.max_cache_size_mb * 1024 * 1024
        ):
            optimizations.append(
                {
                    "type": "cache_size",
                    "current": self.config.max_cache_size_mb,
                    "recommended": int(self.config.max_cache_size_mb * 1.5),
                    "reason": "Cache approaching memory limit",
                }
            )

        return {
            "current_config": {
                "semantic_caching": self.config.enable_semantic_caching,
                "similarity_threshold": self.config.semantic_similarity_threshold,
                "min_quality": self.config.min_response_quality.value,
                "max_cache_size_mb": self.config.max_cache_size_mb,
            },
            "optimizations": optimizations,
            "performance_analysis": analysis,
        }

    def _generate_query_hash(
        self, query: str, context: Optional[dict], user_id: Optional[str]
    ) -> str:
        """Generate hash for query identification.

        Args:
            query: User query
            context: Union context
            user_id: Union user ID

        Returns:
            Query hash
        """
        components = [query.lower().strip()]
        if context:
            components.append(json.dumps(context, sort_keys=True))
        if user_id:
            components.append(str(user_id))

        combined = "|".join(components)
        return hashlib.sha256(combined.encode()).hexdigest()

    def _generate_semantic_key(
        self, query: str, model_name: str, user_id: Optional[str]
    ) -> str:
        """Generate semantic cache key.

        Args:
            query: User query
            model_name: LLM model name
            user_id: Union user ID

        Returns:
            Semantic cache key
        """
        # Normalize query for semantic matching
        normalized_query = query.lower().strip()

        # Generate semantic hash
        semantic_hash = hashlib.sha256(normalized_query.encode()).hexdigest()[:16]

        key_parts = ["llm_semantic", semantic_hash, model_name]
        if user_id:
            key_parts.append(f"user_{user_id}")

        return ":".join(key_parts)

    def _generate_exact_key(
        self,
        query: str,
        context: Optional[dict],
        model_name: str,
        user_id: Optional[str],
    ) -> str:
        """Generate exact match cache key.

        Args:
            query: User query
            context: Union context
            model_name: LLM model name
            user_id: Union user ID

        Returns:
            Exact match cache key
        """
        components = [query.strip()]
        if context:
            components.append(json.dumps(context, sort_keys=True))
        if user_id:
            components.append(str(user_id))

        combined = json.dumps(components, sort_keys=True)
        exact_hash = hashlib.sha256(combined.encode()).hexdigest()

        return f"llm_exact:{model_name}:{exact_hash}"

    def _generate_context_hash(self, context: dict) -> str:
        """Generate hash for context identification.

        Args:
            context: Context dictionary

        Returns:
            Context hash
        """
        return hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()

    def _calculate_optimal_ttl(
        self, quality: ResponseQuality, complexity: QueryComplexity, response: str
    ) -> int:
        """Calculate optimal TTL based on response characteristics.

        Args:
            quality: Response quality
            complexity: Query complexity
            response: Response content

        Returns:
            Optimal TTL in seconds
        """
        if self.config.ttl_by_quality is None or self.config.ttl_by_complexity is None:
            return 1800  # Default 30 minutes if TTL config not set

        base_ttl = self.config.ttl_by_quality[quality]
        complexity_ttl = self.config.ttl_by_complexity[complexity]

        # Use the shorter of quality and complexity TTL
        ttl = min(base_ttl, complexity_ttl)

        # Adjust based on response length (longer responses might be cached longer)
        length_factor = min(1.5, max(0.5, len(response) / 1000))
        ttl = int(ttl * length_factor)

        return max(60, ttl)  # Minimum 1 minute TTL

    async def _get_exact_match(
        self,
        query: str,
        context: Optional[dict],
        model_name: str,
        user_id: Optional[str],
    ) -> Optional[str]:
        """Get exact match from cache.

        Args:
            query: User query
            context: Optional context
            model_name: LLM model name
            user_id: Optional user ID

        Returns:
            Exact match response or None
        """
        exact_key = self._generate_exact_key(query, context, model_name, user_id)
        # Use the base redis service to get the raw value
        cached_data = await self.caching_service.redis.get(exact_key)

        if cached_data:
            try:
                # Parse JSON string to extract response
                parsed_data = json.loads(cached_data)
                response = parsed_data.get("response")
                return response if isinstance(response, str) else None
            except (json.JSONDecodeError, TypeError):
                return None
        return None

    async def _get_semantic_match(
        self,
        query: str,
        _context: Optional[dict],
        model_name: str,
        user_id: Optional[str],
    ) -> Optional[str]:
        """Get semantic match from cache.

        Args:
            query: User query
            context: Optional context
            model_name: LLM model name
            user_id: Optional user ID

        Returns:
            Semantic match response or None
        """
        semantic_key = self._generate_semantic_key(query, model_name, user_id)
        # Use the base redis service to get the raw value
        cached_data = await self.caching_service.redis.get(semantic_key)

        if cached_data:
            try:
                # Parse JSON string to extract response
                parsed_data = json.loads(cached_data)
                # In a real implementation, this would do actual semantic similarity
                # check
                # For now, we'll use a simplified approach
                response = parsed_data.get("response")
                return response if isinstance(response, str) else None
            except (json.JSONDecodeError, TypeError):
                return None
        return None

    def _generate_cache_recommendations(
        self, hit_rate: float, semantic_hit_rate: float
    ) -> list[str]:
        """Generate cache optimization recommendations.

        Args:
            hit_rate: Overall cache hit rate
            semantic_hit_rate: Semantic cache hit rate

        Returns:
            List of recommendations
        """
        recommendations = []

        if hit_rate < 50:
            recommendations.append(
                "Overall cache hit rate is low - consider enabling more aggressive "
                "caching"
            )

        if hit_rate > 90:
            recommendations.append(
                "High cache hit rate - consider reducing TTL to ensure fresh responses"
            )

        if semantic_hit_rate < 5 and self.config.enable_semantic_caching:
            recommendations.append(
                "Low semantic hit rate - consider adjusting similarity threshold"
            )

        if semantic_hit_rate > 30:
            recommendations.append(
                "High semantic hit rate - semantic caching is working well"
            )

        return recommendations


# Global service instance
_llm_cache_service: Optional[LLMResponseCachingService] = None


async def get_llm_cache_service(
    config: Optional[LLMCacheConfig] = None,
    redis_service: Optional[RedisService] = None,
) -> LLMResponseCachingService:
    """Get or create the global LLM cache service.

    Args:
        config: Optional cache configuration
        redis_service: Optional Redis service

    Returns:
        LLM cache service instance
    """
    global _llm_cache_service

    if _llm_cache_service is None:
        if config is None:
            config = LLMCacheConfig()
        if redis_service is None:
            redis_service = RedisService()
            await redis_service.connect()

        _llm_cache_service = LLMResponseCachingService(redis_service, config)

    return _llm_cache_service


# Convenience functions for common LLM caching operations
async def cache_llm_response(
    query: str,
    response: str,
    model_name: str = "gpt-4o-mini",
    user_id: Optional[str] = None,
    context: Optional[dict] = None,
) -> bool:
    """Quick LLM response caching.

    Args:
        query: User query
        response: LLM response
        model_name: Model name
        user_id: Optional user ID
        context: Optional context

    Returns:
        True if cached successfully
    """
    service = await get_llm_cache_service()
    return await service.cache_response(
        query=query,
        response=response,
        model_name=model_name,
        user_id=user_id,
        context=context,
    )


async def get_cached_llm_response(
    query: str,
    model_name: str = "gpt-4o-mini",
    user_id: Optional[str] = None,
    context: Optional[dict] = None,
) -> Optional[str]:
    """Quick cached LLM response retrieval.

    Args:
        query: User query
        model_name: Model name
        user_id: Optional user ID
        context: Optional context

    Returns:
        Cached response or None
    """
    service = await get_llm_cache_service()
    return await service.get_cached_response(
        query=query, model_name=model_name, user_id=user_id, context=context
    )
