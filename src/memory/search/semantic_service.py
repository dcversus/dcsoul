"""Semantic Search Service for PRP-011.

Implements advanced semantic search with hybrid search capabilities,
query expansion, and result ranking algorithms."""

import logging
import time
from typing import Optional, Union, cast

from src.core.types.rag_types import (
    DocumentStoreEntry,
    MetadataDict,
    QueryExpansionResult,
    SearchAnalytics,
    SearchCacheEntry,
    SearchResultWithScore,
    SemanticSearchMetrics,
)

from src.core.services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)


class SearchCache:
    """Cache for search results."""

    def __init__(self, max_size: int = 500) -> None:
        """Initialize search cache."""
        self.max_size = max_size
        self._cache: dict[str, SearchCacheEntry] = {}
        self._access_times: dict[str, float] = {}

    def get(self, key: str) -> Union[list[SearchResultWithScore]]:
        """Get cached search results."""
        if key in self._cache:
            self._access_times[key] = time.time()
            # Cast to the expected type
            return self._cache[key]["results"]
        return None

    def put(
        self,
        key: str,
        results: list[SearchResultWithScore],
        metadata: Optional[MetadataDict] = None,
    ) -> None:
        """Cache search results."""
        if len(self._cache) >= self.max_size:

            def get_access_time(k: str) -> float:
                return float(self._access_times.get(k, 0.0))

            oldest_key = min(
                self._access_times.keys(),
                key=get_access_time,
            )
            del self._cache[oldest_key]
            del self._access_times[oldest_key]

        cache_entry: SearchCacheEntry = {
            "results": results,
            "metadata": metadata or {},
            "created_at": time.time(),
            "access_count": 1,
            "last_accessed": time.time(),
        }
        self._cache[key] = cache_entry
        self._access_times[key] = time.time()

    def clear(self) -> None:
        """Clear cache."""
        self._cache.clear()
        self._access_times.clear()


class QueryExpander:
    """Query expansion for improved search coverage."""

    def __init__(self) -> None:
        """Initialize query expander."""
        # Simple synonym dictionary for demonstration
        self.synonyms = {
            "machine learning": [
                "ml",
                "artificial intelligence",
                "ai",
                "neural networks",
            ],
            "python": ["python programming", "python language"],
            "database": ["db", "data storage", "data management"],
            "api": ["application programming interface", "web service", "endpoint"],
            "algorithm": ["algo", "procedure", "method"],
            "framework": ["library", "toolkit", "platform"],
            "development": ["programming", "coding", "software development"],
            "performance": ["speed", "efficiency", "optimization"],
        }

    async def expand_query(self, query: str) -> QueryExpansionResult:
        """Expand query with synonyms and related terms."""
        expanded_queries = [query.lower()]
        added_terms = []
        synonyms_found = []

        for term, synonyms in self.synonyms.items():
            if term in query.lower():
                expanded_queries.extend(
                    [query.lower().replace(term, synonym) for synonym in synonyms]
                )
                added_terms.extend(synonyms)
                synonyms_found.extend(synonyms)

        # Remove duplicates while preserving order
        seen = set()
        result = []
        for q in expanded_queries:
            if q not in seen:
                seen.add(q)
                result.append(q)

        final_queries = result[:10]  # Limit to 10 expanded queries

        return {
            "original_query": query,
            "expanded_query": " ".join(final_queries),
            "added_terms": list(set(added_terms)),
            "expansion_confidence": min(1.0, len(final_queries) / 5.0),
            "synonyms_found": list(set(synonyms_found)),
            "related_concepts": [],  # Would be populated by more sophisticated
            # expansion
        }


class ResultRanker:
    """Result ranking and re-ranking service."""

    def __init__(self) -> None:
        """Initialize result ranker."""
        self.ranking_factors = {
            "semantic_similarity": 0.4,
            "keyword_match": 0.3,
            "freshness": 0.2,
            "popularity": 0.1,
        }

    def rank_results(
        self, results: list[SearchResultWithScore]
    ) -> list[SearchResultWithScore]:
        """Rank search results using multiple factors."""
        for result in results:
            score = 0.0

            # Semantic similarity score
            semantic_score = result.get("similarity", 0.0)
            score += semantic_score * self.ranking_factors["semantic_similarity"]

            # Keyword match score
            keyword_score = result.get("keyword_score", 0.0)
            score += keyword_score * self.ranking_factors["keyword_match"]

            # Freshness score (newer is better)
            freshness_score = result.get("freshness_score", 0.5)
            score += freshness_score * self.ranking_factors["freshness"]

            # Popularity score
            popularity_score = result.get("popularity_score", 0.5)
            score += popularity_score * self.ranking_factors["popularity"]

            result["final_score"] = score

        # Sort by final score
        def get_final_score(item: SearchResultWithScore) -> float:
            return item.get("final_score", 0.0)

        return sorted(results, key=get_final_score, reverse=True)


class SemanticSearchEngine:
    """Advanced semantic search engine with hybrid capabilities."""

    def __init__(self) -> None:
        """Initialize semantic search engine."""
        self.embedding_service = EmbeddingService()
        self.query_expander = QueryExpander()
        self.result_ranker = ResultRanker()
        self.cache = SearchCache()
        self.document_store: dict[str, DocumentStoreEntry] = {}
        self.analytics: SearchAnalytics = {
            "searches_performed": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "average_response_time": 0.0,
        }

    async def add_document(
        self, doc_id: str, content: str, metadata: Optional[MetadataDict] = None
    ) -> None:
        """Add document to search index."""
        embedding = await self.embedding_service.create_embedding(content)

        self.document_store[doc_id] = {
            "content": content,
            "embedding": embedding,
            "metadata": metadata or {},
            "created_at": time.time(),
            "updated_at": time.time(),
            "access_count": 0,
        }

    async def search(
        self,
        query: str,
        limit: int = 10,
        use_cache: bool = True,
        min_similarity: float = 0.1,
    ) -> list[SearchResultWithScore]:
        """Perform semantic search."""
        start_time = time.time()
        cache_key = f"search:{hash(query)}:{limit}:{min_similarity}"

        # Check cache
        if use_cache:
            cached_results = self.cache.get(cache_key)
            if cached_results:
                self.analytics["cache_hits"] += 1
                return cached_results[:limit]
            self.analytics["cache_misses"] += 1

        # Create query embedding
        query_embedding = await self.embedding_service.create_embedding(query)

        # Find similar documents
        results = []
        for doc_id, doc in self.document_store.items():
            similarity = self.embedding_service.calculate_similarity(
                query_embedding, doc["embedding"]
            )

            if similarity >= min_similarity:
                # Calculate keyword match score
                keyword_score = self._calculate_keyword_score(query, doc["content"])

                result: SearchResultWithScore = {
                    "id": doc_id,
                    "content": doc["content"],
                    "metadata": doc["metadata"],
                    "similarity": similarity,
                    "keyword_score": keyword_score,
                    "freshness_score": self._calculate_freshness_score(doc),
                    "popularity_score": self._calculate_popularity_score(doc),
                    "final_score": 0.0,  # Will be set by ranker
                }
                results.append(result)

        # Rank results
        ranked_results = self.result_ranker.rank_results(results)

        # Update analytics
        search_time = time.time() - start_time
        self.analytics["searches_performed"] += 1
        self._update_average_response_time(search_time)

        # Cache results
        if use_cache:
            cache_metadata: MetadataDict = {
                "query": query,
                "response_time": search_time,
            }
            self.cache.put(
                cache_key,
                ranked_results,
                cache_metadata,
            )

        return ranked_results[:limit]

    async def hybrid_search(
        self,
        query: str,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
        limit: int = 10,
    ) -> list[SearchResultWithScore]:
        """Perform hybrid search combining vector and keyword search."""
        # Semantic search results
        semantic_results = await self.search(query, limit * 2)

        # Keyword search results
        keyword_results = self._keyword_search(query, limit * 2)

        # Combine results
        combined_results = self._combine_search_results(
            semantic_results, keyword_results, vector_weight, keyword_weight
        )

        # Re-rank combined results
        final_results = self.result_ranker.rank_results(combined_results)

        return final_results[:limit]

    async def expand_query(self, query: str) -> QueryExpansionResult:
        """Expand query for better search coverage."""
        return await self.query_expander.expand_query(query)

    def rank_results(
        self, results: list[SearchResultWithScore]
    ) -> list[SearchResultWithScore]:
        """Rank search results."""
        return self.result_ranker.rank_results(results)

    def _calculate_keyword_score(self, query: str, content: str) -> float:
        """Calculate keyword match score."""
        query_terms = query.lower().split()
        content_lower = content.lower()

        matches = sum(1 for term in query_terms if term in content_lower)
        return matches / len(query_terms) if query_terms else 0.0

    def _calculate_freshness_score(self, doc: DocumentStoreEntry) -> float:
        """Calculate freshness score (newer documents get higher scores)."""
        age_days = (time.time() - doc["created_at"]) / (24 * 3600)
        # Score decreases with age, max score for documents < 1 day old
        return max(0.0, 1.0 - age_days / 365)

    def _calculate_popularity_score(self, doc: DocumentStoreEntry) -> float:
        """Calculate popularity score based on access count."""
        # Normalize access count to 0-1 range
        access_counts = [d["access_count"] for d in self.document_store.values()]
        max_access = max(access_counts) if access_counts else 1
        return doc["access_count"] / max_access if max_access > 0 else 0.0

    def _keyword_search(self, query: str, limit: int) -> list[SearchResultWithScore]:
        """Perform simple keyword search."""
        query_terms = query.lower().split()
        results = []

        for doc_id, doc in self.document_store.items():
            content_lower = doc["content"].lower()
            score = sum(1 for term in query_terms if term in content_lower)

            if score > 0:
                result: SearchResultWithScore = {
                    "id": doc_id,
                    "content": doc["content"],
                    "metadata": doc["metadata"],
                    "similarity": score / len(query_terms),  # Normalize
                    "keyword_score": 1.0,  # Perfect keyword match
                    "freshness_score": self._calculate_freshness_score(doc),
                    "popularity_score": self._calculate_popularity_score(doc),
                    "final_score": 0.0,  # Will be calculated later
                }
                results.append(result)

        # Sort by keyword score
        results.sort(
            key=lambda x: x.get("similarity", 0.0),
            reverse=True,
        )
        return results[:limit]

    def _combine_search_results(
        self,
        semantic_results: list[SearchResultWithScore],
        keyword_results: list[SearchResultWithScore],
        vector_weight: float,
        keyword_weight: float,
    ) -> list[SearchResultWithScore]:
        """Combine semantic and keyword search results."""
        combined = {}

        # Add semantic results
        for result in semantic_results:
            combined[result["id"]] = {
                **result,
                "combined_score": result["similarity"] * vector_weight,
            }

        # Add or update with keyword results
        for result in keyword_results:
            if result["id"] in combined:
                # Combine scores
                existing = cast("SearchResultWithScore", combined[result["id"]])
                keyword_contribution = result.get("keyword_score", 0.0) * keyword_weight
                existing["combined_score"] = (
                    existing.get("combined_score", 0.0) + keyword_contribution
                )
                existing["keyword_score"] = result.get("keyword_score", 0.0)
            else:
                combined[result["id"]] = {
                    **result,
                    "combined_score": result["keyword_score"] * keyword_weight,
                    "similarity": 0.0,
                }

        # Convert back to list and sort by combined score
        def get_combined_score(item: SearchResultWithScore) -> float:
            return item.get("combined_score", 0.0)

        combined_results = [cast("SearchResultWithScore", v) for v in combined.values()]
        return sorted(combined_results, key=get_combined_score, reverse=True)

    def _update_average_response_time(self, response_time: float) -> None:
        """Update average response time."""
        total_searches = self.analytics["searches_performed"]
        current_avg = self.analytics["average_response_time"]

        if total_searches == 1:
            self.analytics["average_response_time"] = response_time
        else:
            self.analytics["average_response_time"] = (
                current_avg * (total_searches - 1) + response_time
            ) / total_searches

    def get_analytics(self) -> SemanticSearchMetrics:
        """Get search analytics."""

        metrics: SemanticSearchMetrics = {
            "total_queries": self.analytics["searches_performed"],
            "cache_hits": self.analytics["cache_hits"],
            "cache_misses": self.analytics["cache_misses"],
            "average_query_time": self.analytics["average_response_time"],
            "document_count": len(self.document_store),
            "vocabulary_size": 0,  # Would be calculated from actual vocabulary
            "last_updated": time.time(),
        }
        return metrics

    def clear_cache(self) -> None:
        """Clear search cache."""
        self.cache.clear()

    def reset_analytics(self) -> None:
        """Reset analytics counters."""
        self.analytics = {
            "searches_performed": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "average_response_time": 0.0,
        }
