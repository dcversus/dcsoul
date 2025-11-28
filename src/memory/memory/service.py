"""Memory service for PRP-005: Enhanced memory with VAD emotions and Zettelkasten.
PRP-007: Memory search with semantic vector embeddings and specialized retrieval tools.

This service handles CRUD operations for memories, VAD emotion extraction,
Zettelkasten attribute generation, memory link management, and semantic search.

Based on research:
- A-MEM (NeurIPS 2025): Zettelkasten-inspired agentic memory
- VAD Model: Valence-Arousal-Dominance emotional dimensions
- Knowledge Graphs: Graph-based memory organization
- Sentence Transformers: Semantic search and embeddings
"""

import asyncio
import json
import logging
import re
from datetime import datetime
from typing import TYPE_CHECKING, Optional, Union, cast

from sqlalchemy import and_, asc, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.core.models.memory import Category, Memory, MemoryLink
from src.core.types.service_types import (
    EmotionalAnalysisResult,
    MemoryAnalysisData,
    MemoryGraphPath,
    MemoryLinkSuggestion,
    MemoryUpdateData,
    SerializedMemory,
    VADEmotions,
)
from src.infrastructure.cache.redis_service import redis_service

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None  # type: ignore

if TYPE_CHECKING:
    from src.core.services.llm_service import LLMService
    from src.core.types.shared_types import JSONValue

from src.core.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)

# Type aliases for better readability
MemoryDict = dict[str, object]

# Global embedding model for performance
_embedding_model: Union["SentenceTransformer", None] = None


def get_embedding_model() -> Union["SentenceTransformer", None]:
    """Get or initialize sentence transformer model."""
    global _embedding_model
    if _embedding_model is None:
        try:
            _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Loaded sentence transformer model: all-MiniLM-L6-v2")
        except ImportError:
            logger.warning(
                "sentence-transformers not available, semantic search disabled"
            )
            _embedding_model = None
    return _embedding_model


class MemoryService:
    """Service for managing memories with VAD emotions and Zettelkasten attributes."""

    CACHE_PREFIX = "memory"
    CACHE_TTL = 3600  # 1 hour

    def __init__(self, session: AsyncSession) -> None:
        """
        Initialize memory service.

        Args:
            session: SQLAlchemy async session
        """
        self.session = session
        self._embedding_tasks: set[asyncio.Task[None]] = set()

    async def create_memory(
        self,
        simple_content: str,
        full_content: str,
        importance: int,
        created_by: int,
        category_ids: Union[list[int], None] = None,
        emotion_valence: Union[float, None] = None,
        emotion_arousal: Union[float, None] = None,
        emotion_dominance: Union[float, None] = None,
        emotion_label: Union[str, None] = None,
        keywords: Union[list[str], None] = None,
        tags: Union[list[str], None] = None,
        context_temporal: Union[str, None] = None,
        context_situational: Union[str, None] = None,
    ) -> Memory:
        """
        Create a new memory with VAD emotions and Zettelkasten attributes.

        Args:
            simple_content: Short summary (~500 tokens)
            full_content: Full detailed content (~4000 tokens)
            importance: Importance score (0-9999+)
            created_by: Telegram user ID
            category_ids: List of category IDs to assign
            emotion_valence: VAD valence (-1.0 to 1.0)
            emotion_arousal: VAD arousal (-1.0 to 1.0)
            emotion_dominance: VAD dominance (-1.0 to 1.0)
            emotion_label: Emotion label (joy, sadness, anger, etc.)
            keywords: Key concepts for indexing
            tags: Hierarchical tags
            context_temporal: When this happened
            context_situational: Situation/setting

        Returns:
            Created Memory instance
        """
        memory = Memory(
            simple_content=simple_content,
            full_content=full_content,
            importance=importance,
            created_by=created_by,
            emotion_valence=emotion_valence,
            emotion_arousal=emotion_arousal,
            emotion_dominance=emotion_dominance,
            emotion_label=emotion_label,
            keywords=keywords,  # Memory model handles JSON conversion via property
            tags=tags,  # Memory model handles JSON conversion via property
            context_temporal=context_temporal,
            context_situational=context_situational,
        )

        if category_ids:
            categories_result = await self.session.execute(
                select(Category).where(Category.id.in_(category_ids))
            )
            categories_list = list(categories_result.scalars().all())
            memory.categories = categories_list

        self.session.add(memory)
        await self.session.commit()
        await self.session.refresh(memory, ["categories"])

        await self._invalidate_cache(created_by)

        # Generate embedding asynchronously for semantic search (PRP-007)
        embedding_task = asyncio.create_task(
            self._generate_and_store_embedding(memory.id, full_content),
            name=f"embedding_memory_{memory.id}",
        )
        self._embedding_tasks.add(embedding_task)
        # Clean up completed tasks to prevent memory leaks
        embedding_task.add_done_callback(self._embedding_tasks.discard)

        return memory

    async def create_memory_simple(
        self,
        full_content: str,
        created_by: int,
        categories: Union[list[str], None] = None,
        importance: int = 100,
    ) -> Memory:
        """
        Simplified memory creation method for backward compatibility.

        Args:
            full_content: Full memory content
            categories: List of category paths (e.g., "social.person")
            created_by: Telegram user ID
            importance: Importance score

        Returns:
            Created Memory instance
        """
        # Auto-generate simple content from full content
        simple_content = (
            full_content[:200] + "..." if len(full_content) > 200 else full_content
        )

        # Convert category paths to category IDs
        category_ids = []
        if categories:
            for category_path in categories:
                category = await self.get_category(category_path)
                if category:
                    category_ids.append(category.id)

        return await self.create_memory(
            simple_content=simple_content,
            full_content=full_content,
            importance=importance,
            created_by=created_by,
            category_ids=category_ids,
        )

    async def get_memory(self, memory_id: int) -> Union[Memory, None]:
        """
        Get memory by ID with all relationships loaded.

        Args:
            memory_id: Memory ID

        Returns:
            Memory instance or None if not found
        """
        cache_key = f"{self.CACHE_PREFIX}:{memory_id}"
        # TODO: Fix redis cache deserialization - temporarily disabled due to
        # type issues
        # cached = await redis_service.get_json(cache_key)
        # if cached and isinstance(cached, dict):
        #     return self._deserialize_memory(cast(SerializedMemory, cached))

        result = await self.session.execute(
            select(Memory)
            .where(Memory.id == memory_id)
            .options(
                selectinload(Memory.categories),
                selectinload(Memory.outgoing_links),
                selectinload(Memory.incoming_links),
            )
        )
        memory = result.scalar_one_or_none()

        if memory:
            memory.last_accessed = datetime.utcnow()
            memory.access_count += 1
            await self.session.commit()

            await redis_service.set_json(
                cache_key, self._serialize_memory(memory), self.CACHE_TTL
            )

        return memory

    async def search_memories(
        self,
        user_id: int,
        query: Union[str, None] = None,
        _category_ids: Union[list[int], None] = None,
        min_importance: Union[int, None] = None,
        max_importance: Union[int, None] = None,
        emotion_labels: Union[list[str], None] = None,
        _tags: Union[list[str], None] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Memory]:
        """
        Search memories with filters and pagination.

        Args:
            user_id: Telegram user ID
            query: Text search query (searches in simple_content and keywords)
            category_ids: Filter by category IDs
            min_importance: Minimum importance score
            max_importance: Maximum importance score
            emotion_labels: Filter by emotion labels
            tags: Filter by tags
            limit: Maximum number of results
            offset: Result offset for pagination

        Returns:
            List of Memory instances
        """
        filters = [Memory.created_by == user_id]

        if query:
            filters.append(
                or_(
                    Memory.simple_content.ilike(f"%{query}%"),
                    Memory.full_content.ilike(f"%{query}%"),
                )
            )

        if min_importance is not None:
            filters.append(Memory.importance >= min_importance)

        if max_importance is not None:
            filters.append(Memory.importance <= max_importance)

        if emotion_labels:
            filters.append(Memory.emotion_label.in_(emotion_labels))

        stmt = (
            select(Memory)
            .where(and_(*filters))
            .options(selectinload(Memory.categories))
            .order_by(Memory.importance.desc(), Memory.created_at.desc())
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_memory(
        self,
        memory_id: int,
        updates: MemoryUpdateData,
    ) -> Union[Memory, None]:
        """
        Update memory fields.

        Args:
            memory_id: Memory ID
            updates: Dictionary of field updates

        Returns:
            Updated Memory instance or None if not found
        """
        memory = await self.get_memory(memory_id)
        if not memory:
            return None

        # Update memory fields from TypedDict
        for key, value in updates.items():
            if hasattr(memory, key) and key != "memory_id":  # Don't update the ID
                setattr(memory, key, value)

        memory.updated_at = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(memory)

        await self._invalidate_cache(memory.created_by)

        return memory

    async def delete_memory(self, memory_id: int) -> bool:
        """
        Delete memory by ID.

        Args:
            memory_id: Memory ID

        Returns:
            True if deleted, False if not found
        """
        memory = await self.get_memory(memory_id)
        if not memory:
            return False

        user_id = memory.created_by
        await self.session.delete(memory)
        await self.session.commit()

        await self._invalidate_cache(user_id)

        return True

    async def create_memory_link(
        self,
        from_memory_id: int,
        to_memory_id: int,
        link_type: str,
        strength: float = 1.0,
        context: Union[str, None] = None,
        auto_generated: bool = False,
        created_by: Union[int, None] = None,
    ) -> MemoryLink:
        """
        Create a Zettelkasten-style link between two memories.

        Args:
            from_memory_id: Source memory ID
            to_memory_id: Target memory ID
            link_type: Link type (related, causes, contradicts, elaborates, etc.)
            strength: Link strength (0.0-1.0)
            context: Why this link exists
            auto_generated: Whether link was auto-generated by LLM
            created_by: User ID who created this link (PRP-006)

        Returns:
            Created MemoryLink instance
        """
        link = MemoryLink(
            from_memory_id=from_memory_id,
            to_memory_id=to_memory_id,
            link_type=link_type,
            strength=strength,
            context=context,
            auto_generated=auto_generated,
            created_by=created_by,
        )

        self.session.add(link)
        await self.session.commit()
        await self.session.refresh(link)

        return link

    async def get_linked_memories(
        self,
        memory_id: int,
        direction: str = "both",
    ) -> list[Memory]:
        """
        Get memories linked to a given memory.

        Args:
            memory_id: Memory ID
            direction: Link direction ("outgoing", "incoming", "both")

        Returns:
            List of linked Memory instances
        """
        memory = await self.get_memory(memory_id)
        if not memory:
            return []

        linked_ids = set()

        if direction in ("outgoing", "both"):
            for link in memory.outgoing_links:
                linked_ids.add(link.to_memory_id)

        if direction in ("incoming", "both"):
            for link in memory.incoming_links:
                linked_ids.add(link.from_memory_id)

        if not linked_ids:
            return []

        result = await self.session.execute(
            select(Memory).where(Memory.id.in_(linked_ids))
        )
        return list(result.scalars().all())

    async def get_category(self, full_path: str) -> Union[Category, None]:
        """
        Get category by full path.

        Args:
            full_path: Category full path (e.g., "social.person")

        Returns:
            Category instance or None if not found
        """
        result = await self.session.execute(
            select(Category).where(Category.full_path == full_path)
        )
        return result.scalar_one_or_none()

    async def get_categories_by_domain(self, domain: str) -> list[Category]:
        """
        Get all categories in a domain.

        Args:
            domain: Domain name (self, social, knowledge, interest, episode, meta)

        Returns:
            List of Category instances
        """
        result = await self.session.execute(
            select(Category).where(Category.domain == domain).order_by(Category.name)
        )
        return list(result.scalars().all())

    async def _invalidate_cache(self, user_id: int) -> None:
        """
        Invalidate user's memory caches.

        Note: Currently invalidates individual memory cache.
        Future: Implement pattern-based deletion when needed.

        Args:
            user_id: Telegram user ID
        """

    async def create_memory_version(
        self,
        memory_id: int,
        new_full_content: str,
        created_by: int,
        llm_service: Optional["LLMService"] = None,
    ) -> Memory:
        """Create new version of memory (never deletes original).

        Implements PRP-006 versioning: preserves history, copies relations,
        applies compaction if needed.

        Args:
            memory_id: ID of memory to version
            new_full_content: Updated content
            created_by: User creating this version
            llm_service: Union LLM service for compaction

        Returns:
            New Memory version
        """

        if llm_service is None:
            llm_service = get_llm_service()

        original = await self.get_memory(memory_id)
        if not original:
            raise ValueError(f"Memory {memory_id} not found")

        token_count = len(new_full_content) / 4
        if token_count > 3800:
            linked = await self.get_linked_memories(memory_id)
            related_summary = "\n".join([f"- {m.simple_content}" for m in linked[:5]])
            new_full_content = await llm_service.compact_memory(
                new_full_content, related_summary
            )

        simple_content = new_full_content[:2000]

        new_version = Memory(
            simple_content=simple_content,
            full_content=new_full_content,
            importance=original.importance,
            version=original.version + 1,
            parent_id=original.parent_id or original.id,
            created_by=created_by,
            emotion_valence=original.emotion_valence,
            emotion_arousal=original.emotion_arousal,
            emotion_dominance=original.emotion_dominance,
            emotion_label=original.emotion_label,
            keywords=original.keywords,
            tags=original.tags,
            context_temporal=original.context_temporal,
            context_situational=original.context_situational,
        )

        category_ids = [category.id for category in original.categories]
        categories_result = await self.session.execute(
            select(Category).where(Category.id.in_(category_ids))
        )
        categories_list = list(categories_result.scalars().all())
        new_version.categories = categories_list

        self.session.add(new_version)
        await self.session.commit()
        await self.session.refresh(new_version, ["categories"])

        for link in original.outgoing_links:
            await self.create_memory_link(
                from_memory_id=new_version.id,
                to_memory_id=link.to_memory_id,
                link_type=link.link_type,
                strength=link.strength,
                context=link.context,
                auto_generated=True,
            )

        await self._invalidate_cache(created_by)

        return new_version

    async def get_memory_versions(self, memory_id: int) -> list[Memory]:
        """Get all versions of a memory.

        Args:
            memory_id: ID of any version in the chain

        Returns:
            List of all versions, sorted by version number
        """
        memory = await self.get_memory(memory_id)
        if not memory:
            return []

        root_id = memory.parent_id or memory.id

        result = await self.session.execute(
            select(Memory)
            .where(or_(Memory.id == root_id, Memory.parent_id == root_id))
            .order_by(Memory.version.asc())
        )

        return list(result.scalars().all())

    async def create_enhanced_link(
        self,
        from_memory_id: int,
        to_memory_id: int,
        _created_by: int,
        llm_service: Optional["LLMService"] = None,
    ) -> MemoryLink:
        """Create link with LLM-calculated strength and reason.

        Uses PRP-006 relation scoring to determine link strength
        and generate reasoning automatically.

        Args:
            from_memory_id: Source memory ID
            to_memory_id: Target memory ID
            created_by: User creating link
            llm_service: Union LLM service

        Returns:
            Created MemoryLink
        """

        if llm_service is None:
            llm_service = get_llm_service()

        memory_a = await self.get_memory(from_memory_id)
        memory_b = await self.get_memory(to_memory_id)

        if not memory_a or not memory_b:
            raise ValueError("One or both memories not found")

        strength = await llm_service.calculate_relation_strength(
            memory_a.full_content, memory_b.full_content
        )

        reason = await llm_service.generate_relation_reason(
            memory_a.full_content, memory_b.full_content
        )

        link_type = (
            "critical"
            if strength > 0.8
            else "strong"
            if strength > 0.6
            else "moderate"
            if strength > 0.4
            else "related"
        )

        return await self.create_memory_link(
            from_memory_id=from_memory_id,
            to_memory_id=to_memory_id,
            link_type=link_type,
            strength=strength,
            context=reason,
            auto_generated=True,
        )

    async def suggest_memory_links(
        self,
        memory_id: int,
        limit: int = 5,
        min_strength: float = 0.3,
    ) -> list[MemoryLinkSuggestion]:
        """Suggest potential links for a memory using semantic similarity and
        LLM analysis.

        Implements A-MEM inspired dynamic linking by finding related memories
        and calculating connection strength.

        Args:
            memory_id: Memory ID to find links for
            limit: Maximum number of suggestions to return
            min_strength: Minimum connection strength threshold

        Returns:
            List of memory link suggestions with strength and reasoning
        """

        # Get the target memory
        target_memory = await self.get_memory(memory_id)
        if not target_memory:
            return []

        # Get candidate memories (excluding self and direct links)
        existing_links = await self.get_linked_memories(memory_id)
        existing_ids = {memory_id} | {link.id for link in existing_links}

        # Search for semantically similar memories
        candidates = await self.search_memories(
            user_id=target_memory.created_by,
            query=target_memory.simple_content[:100],  # Use simple content for search
            limit=limit * 2,  # Get more candidates to filter
            min_importance=100,
        )

        llm_service = get_llm_service()
        suggestions: list[MemoryLinkSuggestion] = []

        for candidate in candidates:
            if candidate.id in existing_ids:
                continue

            try:
                # Calculate relationship strength using LLM
                strength = await llm_service.calculate_relation_strength(
                    target_memory.full_content, candidate.full_content
                )

                if strength >= min_strength:
                    # Generate link reasoning
                    reasoning = await llm_service.generate_relation_reason(
                        target_memory.full_content, candidate.full_content
                    )

                    # Determine link type based on strength
                    if strength > 0.8:
                        link_type = "critical"
                    elif strength > 0.6:
                        link_type = "strong"
                    elif strength > 0.4:
                        link_type = "moderate"
                    else:
                        link_type = "related"

                    suggestions.append(
                        MemoryLinkSuggestion(
                            suggestion_id=f"link_{memory_id}_{candidate.id}",
                            source_memory_id=memory_id,
                            target_memory_id=candidate.id,
                            confidence_score=strength,
                            relationship_type=link_type,
                            suggested_reason=reasoning
                            or "Semantic similarity detected",
                            created_at=datetime.utcnow(),
                        )
                    )

            except Exception as e:
                logger.warning(f"Failed to analyze link to memory {candidate.id}: {e}")
                continue

        # Sort by confidence score and limit results
        suggestions.sort(key=lambda x: x.confidence_score, reverse=True)
        return suggestions[:limit]

    async def build_memory_graph_path(
        self,
        start_memory_id: int,
        end_memory_id: int,
        max_depth: int = 3,
    ) -> Optional[MemoryGraphPath]:
        """Build a traversal path between two memories in the knowledge graph.

        Implements graph traversal to find connection paths between memories,
        useful for memory association and context building.

        Args:
            start_memory_id: Starting memory ID
            end_memory_id: Target memory ID
            max_depth: Maximum traversal depth

        Returns:
            Memory graph path if found, None otherwise
        """
        if start_memory_id == end_memory_id:
            return {"nodes": [], "links": [], "total_strength": 0.0, "path_length": 0}

        visited = set[int]()
        queue: list[tuple[int, list[int], float]] = [(start_memory_id, [], 0.0)]

        while queue and len(queue[0][1]) < max_depth:
            current_id, path, total_strength = queue.pop(0)

            if current_id in visited:
                continue

            visited.add(current_id)

            # Get current memory details
            current_memory = await self.get_memory(current_id)
            if not current_memory:
                continue

            # Get outgoing links
            links_result = await self.session.execute(
                select(MemoryLink)
                .where(MemoryLink.from_memory_id == current_id)
                .order_by(MemoryLink.strength.desc())
            )
            links = list(links_result.scalars().all())

            for link in links:
                next_id = link.to_memory_id
                if next_id in visited:
                    continue

                new_path = [*path, current_id]
                new_strength = total_strength + link.strength

                if next_id == end_memory_id:
                    # Found target - build complete path
                    all_path_ids = [*new_path, next_id]
                    nodes: list[dict[str, JSONValue]] = []
                    all_links: list[dict[str, JSONValue]] = []

                    # Build node and link lists
                    for pid in all_path_ids:
                        memory = await self.get_memory(pid)
                        if memory:
                            nodes.append(
                                {
                                    "id": pid,
                                    "content": memory.simple_content,
                                    "importance": memory.importance,
                                    "emotion_label": memory.emotion_label,
                                    "categories": [c.name for c in memory.categories],
                                    "keywords": [
                                        kw
                                        for sublist in memory.keywords or []
                                        for kw in (sublist if sublist else [])
                                    ]
                                    if memory.keywords is not None
                                    else [],
                                    "links_in": 0,  # Would require additional queries
                                    "links_out": 0,
                                }
                            )

                    return {
                        "nodes": nodes,
                        "links": all_links,
                        "total_strength": new_strength,
                        "path_length": len(all_path_ids) - 1,
                    }

                queue.append((next_id, new_path, new_strength))

        return None

    # PRP-007: Semantic search and vector embeddings

    async def create_embedding(self, text: str) -> Union[list[float]]:
        """Generate embedding vector for text."""
        model = get_embedding_model()
        if model is None:
            logger.warning("Embedding model not available")
            return None

        try:
            embedding = model.encode(text)
            return cast("list[float]", embedding.tolist())
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            return None

    async def _generate_and_store_embedding(self, memory_id: int, content: str) -> None:
        """Background task to generate and store embedding."""
        try:
            embedding = await self.create_embedding(content)
            if embedding is None:
                return

            # Update memory with embedding
            result = await self.session.execute(
                select(Memory).where(Memory.id == memory_id)
            )
            memory = result.scalar_one_or_none()
            if memory:
                # Always store embedding as JSON string for database compatibility
                memory.embedding = json.dumps(embedding)

                await self.session.commit()
                await self._invalidate_cache(memory.created_by)

                logger.info(f"Generated embedding for memory {memory_id}")
        except Exception as e:
            logger.error(f"Failed to generate embedding for memory {memory_id}: {e}")

    async def semantic_search(
        self,
        query: str,
        user_id: int,
        categories: Optional[list[str]] = None,
        min_importance: int = 0,
        limit: int = 10,
    ) -> list[MemoryDict]:
        """Search memories by semantic similarity."""
        model = get_embedding_model()
        if model is None:
            logger.warning("Semantic search not available - no embedding model")
            return []

        try:
            # Generate query embedding
            query_embedding = await self.create_embedding(query)
            if query_embedding is None:
                return []

            # Build base query
            stmt = select(Memory).where(Memory.created_by == user_id)

            # Filter by categories if provided
            if categories:
                stmt = stmt.join(Memory.categories).where(
                    Category.full_path.in_(categories)
                )

            # Filter by importance
            stmt = stmt.where(Memory.importance >= min_importance)

            # For now, always use fallback semantic search
            # TODO: Implement vector similarity search when pgvector operators are
            # available
            return await self._fallback_semantic_search(
                query, user_id, categories, min_importance, limit
            )
        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
            return []

    async def _fallback_semantic_search(
        self,
        query: str,
        user_id: int,
        categories: Optional[list[str]] = None,
        min_importance: int = 0,
        limit: int = 10,
    ) -> list[MemoryDict]:
        """Fallback semantic search using basic text matching when pgvector
        unavailable."""
        # Extract keywords from query
        keywords = query.lower().split()

        # Build search query
        filters = [Memory.created_by == user_id, Memory.importance >= min_importance]

        if keywords:
            search_conditions = [
                or_(
                    Memory.simple_content.ilike(f"%{keyword}%"),
                    Memory.full_content.ilike(f"%{keyword}%"),
                )
                for keyword in keywords
            ]
            filters.append(and_(*search_conditions))

        stmt = (
            select(Memory)
            .where(and_(*filters))
            .options(selectinload(Memory.categories))
            .order_by(Memory.importance.desc(), Memory.created_at.desc())
            .limit(limit)
        )

        # Filter by categories if provided
        if categories:
            stmt = stmt.join(Memory.categories).where(
                Category.full_path.in_(categories)
            )

        results = await self.session.execute(stmt)

        return [
            {
                "id": m.id,
                "simple_content": m.simple_content,
                "importance": m.importance,
                "categories": [c.full_path for c in m.categories],
                "emotion_label": m.emotion_label,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in results.scalars().all()
        ]

    # PRP-007: Specialized retrieval tools

    async def get_all_friends(self, user_id: int) -> list[MemoryDict]:
        """Get summary of all person-category memories."""
        stmt = (
            select(Memory)
            .join(Memory.categories)
            .where(
                and_(
                    Memory.created_by == user_id, Category.full_path == "social.person"
                )
            )
            .options(selectinload(Memory.categories))
            .order_by(Memory.importance.desc())
        )

        memories = await self.session.execute(stmt)

        return [
            {
                "id": m.id,
                "name": self._extract_person_name(m.simple_content),
                "summary": m.simple_content,
                "importance": m.importance,
                "emotion_label": m.emotion_label,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in memories.scalars().all()
        ]

    async def get_panic_attacks(self, user_id: int) -> list[MemoryDict]:
        """Get all emotion:panic memories."""
        stmt = (
            select(Memory)
            .join(Memory.categories)
            .where(
                and_(
                    Memory.created_by == user_id,
                    Category.full_path == "self.emotion",
                    Memory.simple_content.ilike("%panic%"),
                )
            )
            .options(selectinload(Memory.categories))
            .order_by(Memory.created_at.desc())
        )

        memories = await self.session.execute(stmt)

        return [
            {
                "id": m.id,
                "date": m.created_at.date().isoformat() if m.created_at else None,
                "summary": m.simple_content,
                "importance": m.importance,
                "emotion_label": m.emotion_label,
                "full_content": m.full_content,
            }
            for m in memories.scalars().all()
        ]

    async def get_interests(self, user_id: int) -> list[MemoryDict]:
        """Get all interest category memories."""
        stmt = (
            select(Memory)
            .join(Memory.categories)
            .where(and_(Memory.created_by == user_id, Category.full_path == "interest"))
            .options(selectinload(Memory.categories))
            .order_by(Memory.importance.desc())
        )

        memories = await self.session.execute(stmt)

        return [
            {
                "id": m.id,
                "interest": self._extract_interest_name(m.simple_content),
                "summary": m.simple_content,
                "importance": m.importance,
                "keywords": m.keywords,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in memories.scalars().all()
        ]

    async def search_by_person(
        self, user_id: int, person_name: str
    ) -> list[MemoryDict]:
        """Find all memories mentioning a specific person."""
        # Use semantic search for better matching
        results = await self.semantic_search(
            query=f"memories about {person_name}", user_id=user_id, limit=50
        )

        # Filter by name mention for more precise results
        return [
            r
            for r in results
            if person_name.lower() in str(r.get("simple_content", "")).lower()
        ]

    async def search_by_emotion(self, user_id: int, emotion: str) -> list[MemoryDict]:
        """Find memories with specific emotional signal."""
        return await self.semantic_search(
            query=f"{emotion} feeling emotion",
            user_id=user_id,
            categories=["self.emotion"],
            limit=20,
        )

    async def search_across_versions(
        self, user_id: int, query: str, limit: int = 10
    ) -> list[MemoryDict]:
        """Search across all memory versions."""
        model = get_embedding_model()
        if model is None:
            # Fallback to basic search
            memories = await self.search_memories(
                user_id=user_id, query=query, limit=limit
            )
            return [
                {
                    "id": memory.id,
                    "simple_content": memory.simple_content,
                    "importance": memory.importance,
                    "created_at": memory.created_at.isoformat()
                    if memory.created_at
                    else None,
                }
                for memory in memories
            ]

        try:
            query_embedding = await self.create_embedding(query)
            if query_embedding is None:
                return []

            # For now, use basic search
            # TODO: Implement vector similarity search when pgvector operators are
            # available
            memories = await self.search_memories(
                user_id=user_id, query=query, limit=limit
            )
            return [
                {
                    "id": memory.id,
                    "simple_content": memory.simple_content,
                    "importance": memory.importance,
                    "created_at": memory.created_at.isoformat()
                    if memory.created_at
                    else None,
                }
                for memory in memories
            ]
        except Exception as e:
            logger.error(f"Cross-version search failed: {e}")
            return []

    def _extract_person_name(self, content: str) -> str:
        """Extract person name from memory content."""
        lines = content.split("\n")
        for line in lines:
            if "name:" in line.lower():
                return line.split(":", 1)[1].strip()
        # Fallback: try to extract from content
        words = content.split()
        for word in words:
            if word.istitle() and len(word) > 2:
                return word
        return "Unknown"

    def _extract_interest_name(self, content: str) -> str:
        """Extract interest name from memory content."""
        lines = content.split("\n")
        for line in lines:
            if any(
                keyword in line.lower()
                for keyword in ["interest:", "hobby:", "activity:"]
            ):
                return line.split(":", 1)[1].strip()
        # Fallback: return first 50 characters
        return content[:50] + ("..." if len(content) > 50 else "")

    def _serialize_memory(self, memory: Memory) -> SerializedMemory:
        """
        Serialize Memory instance to JSON-compatible dict.

        Args:
            memory: Memory instance

        Returns:
            Dictionary representation
        """
        return {
            "id": memory.id,
            "simple_content": memory.simple_content,
            "full_content": memory.full_content,
            "importance": memory.importance,
            "emotion_valence": memory.emotion_valence,
            "emotion_arousal": memory.emotion_arousal,
            "emotion_dominance": memory.emotion_dominance,
            "emotion_label": memory.emotion_label,
            "keywords": [
                kw
                for sublist in memory.keywords or []
                for kw in (sublist if sublist else [])
            ]
            if memory.keywords is not None
            else [],
            "tags": [
                tag
                for sublist in memory.tags or []
                for tag in (sublist if sublist else [])
            ]
            if memory.tags is not None
            else [],
            "context_temporal": memory.context_temporal,
            "context_situational": memory.context_situational,
            "version": memory.version,
            "parent_id": memory.parent_id,
            "evolution_triggers": [
                t
                for sublist in memory.evolution_triggers or []
                for t in (sublist if sublist else [])
            ]
            if memory.evolution_triggers is not None
            else [],
            "created_by": memory.created_by,
            "created_at": memory.created_at.isoformat() if memory.created_at else None,
            "updated_at": memory.updated_at.isoformat() if memory.updated_at else None,
            "last_accessed": memory.last_accessed.isoformat()
            if memory.last_accessed
            else None,
            "access_count": memory.access_count,
        }

    def _deserialize_memory(self, data: SerializedMemory) -> Memory:
        """
        Deserialize JSON dict to Memory instance (cached data only).

        Args:
            data: Dictionary representation

        Returns:
            Memory instance
        """
        return Memory(
            id=data["id"],
            simple_content=data["simple_content"],
            full_content=data["full_content"],
            importance=data["importance"],
            emotion_valence=data.get("emotion_valence"),
            emotion_arousal=data.get("emotion_arousal"),
            emotion_dominance=data.get("emotion_dominance"),
            emotion_label=data.get("emotion_label"),
            keywords=data.get("keywords"),
            tags=data.get("tags"),
            context_temporal=data.get("context_temporal"),
            context_situational=data.get("context_situational"),
            version=data["version"],
            parent_id=data.get("parent_id"),
            evolution_triggers=data.get("evolution_triggers"),
            created_by=data["created_by"],
            created_at=datetime.fromisoformat(data["created_at"])  # type: ignore[arg-type]
            if data.get("created_at")
            else None,
            updated_at=datetime.fromisoformat(data["updated_at"])  # type: ignore[arg-type]
            if data.get("updated_at")
            else None,
            last_accessed=datetime.fromisoformat(data["last_accessed"])  # type: ignore[arg-type]
            if data.get("last_accessed")
            else None,
            access_count=data["access_count"],
        )

    async def vad_triggered_memory_analysis(
        self,
        message: str,
        user_id: int,
        vad_scores: VADEmotions,
        _emotional_analysis: EmotionalAnalysisResult,
        is_admin: bool = False,
    ) -> MemoryAnalysisData:
        """
        Analyze message for memory creation using VAD scores and emotional context.

        This method implements VAD-triggered memory automation by analyzing
        emotional intensity and determining memory creation needs based on
        valence, arousal, and dominance scores.

        Args:
            message: The message content to analyze
            user_id: User ID who sent the message
            vad_scores: VAD emotion scores from CoT analysis
            emotional_analysis: Complete emotional analysis result
            is_admin: Whether user is admin (affects processing priority)

        Returns:
            Memory analysis data with creation decisions and metadata
        """

        # Calculate emotional intensity for memory triggering
        emotional_intensity = self._calculate_emotional_intensity(vad_scores)

        # Determine if memory should be created based on VAD thresholds
        should_memorize = self._should_create_memory_from_vad(
            vad_scores, emotional_intensity, is_admin
        )

        if not should_memorize:
            return {
                "should_memorize": False,
                "memorize_reason": (
                    "Low emotional significance - VAD scores below threshold"
                ),
                "primary_category": None,
                "secondary_categories": [],
                "importance_score": 10,
                "simple_content": "",
                "key_facts": [],
                "emotional_context": "",
                "keywords": [],
                "should_associate": False,
                "association_types": [],
                "updates_existing": False,
                "memory_emotion": "neutral",
                "emotion_intensity": emotional_intensity,
                "trust_change": 0.0,
                "friendship_change": 0.0,
                "familiarity_change": 0.0,
            }

        # Use LLM to extract memory content and categorization
        llm_service = get_llm_service()

        prompt = f"""Analyze this message for memory creation based on emotional
        significance.

Message: "{message}"
User ID: {user_id}
Admin User: {is_admin}

VAD Emotional Analysis:
- Valence (Positivity): {vad_scores.valence:.2f}
- Arousal (Energy): {vad_scores.arousal:.2f}
- Dominance (Control): {vad_scores.dominance:.2f}
- Emotional Intensity: {emotional_intensity:.2f}

Extract and categorize this for memory storage:

1. Primary Category (choose one):
   - social.person (information about a person)
   - social.relationship (relationship dynamics)
   - knowledge.tech_domain (technical knowledge)
   - knowledge.project (project information)
   - interest.tech_preference (tech preferences)
   - interest.humor (humor/jokes)
   - episode.event (significant events)
   - episode.success (achievements/successes)
   - meta.learning (learning insights)

2. Secondary Categories (up to 2 more from the same list)

3. Importance Score (0-9999):
   - Admin users: 1000-5000 for important content
   - Regular users: 100-1000 for notable content
   - Base: 100 + (emotional_intensity * 500)

4. Simple Content (brief summary under 200 chars)

5. Key Facts (extract 2-4 important facts)

6. Emotional Context (describe the emotional significance)

7. Keywords (5-10 key concepts for search)

8. Should Associate: True if this relates to existing memories

9. Association Types: ['temporal', 'thematic', 'personal', 'technical']

10. Updates Existing: True if this updates previous information

11. Memory Emotion: Overall emotional classification

12. Relationship Changes:
    - Trust Change (-1.0 to 1.0)
    - Friendship Change (-1.0 to 1.0)
    - Familiarity Change (-1.0 to 1.0)

Return JSON with these fields."""

        try:
            response = await llm_service.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=800,
                temperature=0.3,
            )

            content = response.choices[0].message.content or "{}"
            analysis: dict[str, JSONValue] = json.loads(content)

            # Helper function to safely extract values
            def get_float(key: str, default: float = 0.0) -> float:
                value = analysis.get(key, default)
                if isinstance(value, (int, float)):
                    return float(value)
                try:
                    return float(str(value))
                except (ValueError, TypeError):
                    return default

            def get_int(key: str, default: int = 0) -> int:
                value = analysis.get(key, default)
                if isinstance(value, int):
                    return value
                try:
                    return int(str(value))
                except (ValueError, TypeError):
                    return default

            def get_str_list(
                key: str,
                default: Optional[list[str]] = None,
                limit: Optional[int] = None,
            ) -> list[str]:
                value = analysis.get(key, default or [])
                if isinstance(value, list):
                    result = [str(item) for item in value if item is not None]
                else:
                    result = [str(value)] if value is not None else []
                return result[:limit] if limit else result

            # Ensure all required fields are present with defaults
            return {
                "should_memorize": True,
                "memorize_reason": (
                    f"High emotional significance "
                    f"(intensity: {emotional_intensity:.2f})"
                ),
                "primary_category": str(
                    analysis.get("primary_category", "episode.event")
                ),
                "secondary_categories": get_str_list("secondary_categories", [], 2),
                "importance_score": get_int(
                    "importance_score", 100 + int(emotional_intensity * 500)
                ),
                "simple_content": str(analysis.get("simple_content", message[:200])),
                "key_facts": get_str_list("key_facts", [], 4),
                "emotional_context": str(
                    analysis.get(
                        "emotional_context",
                        f"VAD: valence={vad_scores.valence:.2f}, "
                        f"arousal={vad_scores.arousal:.2f}",
                    )
                ),
                "keywords": get_str_list("keywords", [], 10),
                "should_associate": bool(analysis.get("should_associate", False)),
                "association_types": get_str_list("association_types", [], 3),
                "updates_existing": bool(analysis.get("updates_existing", False)),
                "memory_emotion": str(analysis.get("memory_emotion", "significant")),
                "emotion_intensity": emotional_intensity,
                "trust_change": get_float("trust_change", 0.0),
                "friendship_change": get_float("friendship_change", 0.0),
                "familiarity_change": get_float("familiarity_change", 0.0),
            }

        except Exception as e:
            logger.error(f"VAD-triggered memory analysis failed: {e}")

            # Fallback analysis
            return {
                "should_memorize": True,
                "memorize_reason": (
                    f"Emotional significance detected "
                    f"(intensity: {emotional_intensity:.2f})"
                ),
                "primary_category": "episode.event",
                "secondary_categories": [],
                "importance_score": int(100 + emotional_intensity * 500),
                "simple_content": message[:200],
                "key_facts": [message[:100]] if len(message) > 20 else [],
                "emotional_context": "VAD emotional response detected",
                "keywords": self._extract_keywords_from_message(message)[:5],
                "should_associate": emotional_intensity > 0.7,
                "association_types": ["temporal"] if emotional_intensity > 0.7 else [],
                "updates_existing": False,
                "memory_emotion": "emotional",
                "emotion_intensity": emotional_intensity,
                "trust_change": min(0.1, emotional_intensity * 0.1),
                "friendship_change": min(0.1, emotional_intensity * 0.1),
                "familiarity_change": min(0.1, emotional_intensity * 0.1),
            }

    def _calculate_emotional_intensity(self, vad_scores: VADEmotions) -> float:
        """
        Calculate overall emotional intensity from VAD scores.

        Args:
            vad_scores: VAD emotion scores

        Returns:
            Emotional intensity score (0.0 to 1.0)
        """
        # Calculate absolute emotional intensity
        valence_intensity = abs(vad_scores.valence)  # Distance from neutral
        arousal_intensity = vad_scores.arousal  # Already 0-1
        dominance_intensity = (
            abs(vad_scores.dominance - 0.5) * 2
        )  # Distance from center

        # Weighted combination (arousal is most important for intensity)
        intensity = (
            valence_intensity * 0.3
            + arousal_intensity * 0.5
            + dominance_intensity * 0.2
        )

        return min(1.0, intensity)  # Cap at 1.0

    def _should_create_memory_from_vad(
        self,
        vad_scores: VADEmotions,
        emotional_intensity: float,
        is_admin: bool,
    ) -> bool:
        """
        Determine if memory should be created based on VAD scores.

        Args:
            vad_scores: VAD emotion scores
            emotional_intensity: Calculated emotional intensity
            is_admin: Whether user is admin (lowers threshold)

        Returns:
            True if memory should be created
        """
        # Base thresholds
        intensity_threshold = 0.3 if is_admin else 0.5

        # High arousal always triggers memory (excitement/stress)
        if vad_scores.arousal > 0.7:
            return True

        # Strong valence (very positive or very negative) triggers memory
        if abs(vad_scores.valence) > 0.6:
            return True

        # High emotional intensity triggers memory
        if emotional_intensity > intensity_threshold:
            return True

        # Dominance changes (control shifts) for admin users
        return bool(is_admin and abs(vad_scores.dominance - 0.5) > 0.4)

    def _extract_keywords_from_message(self, message: str) -> list[str]:
        """
        Extract simple keywords from message for fallback analysis.

        Args:
            message: Message content

        Returns:
            List of keywords
        """

        # Simple keyword extraction with explicit type
        words: list[str] = re.findall(r"\b\w+\b", message.lower())

        # Filter out common stop words
        stop_words = {
            "the",
            "is",
            "at",
            "which",
            "on",
            "a",
            "an",
            "and",
            "or",
            "but",
            "in",
            "with",
            "to",
            "for",
            "of",
            "as",
            "by",
            "that",
            "this",
            "it",
            "from",
            "are",
            "was",
            "will",
            "be",
            "been",
            "have",
            "has",
        }

        keywords = [word for word in words if word not in stop_words and len(word) > 2]

        return keywords[:10]  # Return top 10

    async def create_vad_triggered_memory(
        self,
        message: str,
        user_id: int,
        vad_scores: VADEmotions,
        emotional_analysis: EmotionalAnalysisResult,
        is_admin: bool = False,
    ) -> Optional[Memory]:
        """
        Create memory triggered by VAD emotional analysis.

        This method combines VAD analysis with memory creation to automatically
        create memories when emotional thresholds are exceeded.

        Args:
            message: The message content
            user_id: User ID who sent the message
            vad_scores: VAD emotion scores
            emotional_analysis: Complete emotional analysis result
            is_admin: Whether user is admin

        Returns:
            Created memory or None if no memory created
        """
        # Analyze memory creation needs
        memory_data = await self.vad_triggered_memory_analysis(
            message, user_id, vad_scores, emotional_analysis, is_admin
        )

        if not memory_data["should_memorize"]:
            return None

        try:
            # Convert categories to IDs
            category_ids = []
            primary_category_name = memory_data["primary_category"]
            if primary_category_name:
                primary_category = await self.get_category(primary_category_name)
                if primary_category:
                    category_ids.append(primary_category.id)

            for cat_name in memory_data["secondary_categories"]:
                category = await self.get_category(cat_name)
                if category:
                    category_ids.append(category.id)

            # Create memory with VAD emotional data
            memory = await self.create_memory(
                simple_content=memory_data["simple_content"],
                full_content=message,
                importance=memory_data["importance_score"],
                created_by=user_id,
                category_ids=category_ids,
                emotion_valence=vad_scores.valence,
                emotion_arousal=vad_scores.arousal,
                emotion_dominance=vad_scores.dominance,
                emotion_label=memory_data["memory_emotion"],
                keywords=memory_data["keywords"],
                tags=(
                    [memory_data["primary_category"]]
                    + memory_data["secondary_categories"]
                )
                if memory_data["primary_category"]
                else memory_data["secondary_categories"],
                context_temporal=datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                context_situational=(
                    f"VAD intensity: {memory_data['emotion_intensity']:.2f}"
                ),
            )

            # If association suggested, create links to related memories
            if memory_data["should_associate"] and memory_data["association_types"]:
                await self._create_vad_memory_associations(
                    memory.id, memory_data["association_types"], user_id
                )

            logger.info(
                f"Created VAD-triggered memory {memory.id} for user {user_id} "
                f"(intensity: {memory_data['emotion_intensity']:.2f}, "
                f"emotion: {memory_data['memory_emotion']})"
            )

            return memory

        except Exception as e:
            logger.error(f"Failed to create VAD-triggered memory: {e}")
            return None

    async def _create_vad_memory_associations(
        self,
        memory_id: int,
        association_types: list[str],
        user_id: int,
    ) -> None:
        """
        Create automatic memory associations for VAD-triggered memories.

        Args:
            memory_id: ID of the newly created memory
            association_types: Types of associations to create
            user_id: User ID for context
        """
        try:
            # Find recent memories for potential associations
            recent_memories = await self.get_user_memories(
                user_id=user_id, limit=10, order_by="created_at", ascending=False
            )

            # Exclude the newly created memory
            recent_memories = [m for m in recent_memories if m.id != memory_id]

            if not recent_memories:
                return

            # Create associations based on type
            for association_type in association_types[:3]:  # Limit to 3 associations
                if association_type == "temporal":
                    # Link with most recent memory
                    target = recent_memories[0] if recent_memories else None
                elif association_type == "thematic":
                    # Find memory with similar keywords
                    target = await self._find_thematically_similar_memory(
                        memory_id, recent_memories
                    )
                elif association_type == "personal":
                    # Find memory about same person (if available)
                    target = await self._find_personal_connection_memory(
                        memory_id, recent_memories
                    )
                else:
                    # Default to most recent
                    target = recent_memories[0] if recent_memories else None

                if target:
                    await self.create_memory_link(
                        from_memory_id=memory_id,
                        to_memory_id=target.id,
                        link_type=association_type,
                        strength=0.5,
                        auto_generated=True,
                        created_by=user_id,
                    )

        except Exception as e:
            logger.error(f"Failed to create VAD memory associations: {e}")

    async def _find_thematically_similar_memory(
        self, memory_id: int, candidate_memories: list[Memory]
    ) -> Optional[Memory]:
        """
        Find thematically similar memory from candidates.

        Args:
            memory_id: ID of reference memory
            candidate_memories: List of candidate memories

        Returns:
            Most similar memory or None
        """
        reference_memory = await self.get_memory(memory_id)
        if not reference_memory:
            return None

        # Simple keyword overlap analysis
        ref_keywords = set(reference_memory.keywords or [])

        best_match = None
        best_overlap = 0

        for candidate in candidate_memories:
            candidate_keywords = set(candidate.keywords or [])
            overlap = len(ref_keywords.intersection(candidate_keywords))

            if overlap > best_overlap and overlap > 0:
                best_overlap = overlap
                best_match = candidate

        return best_match

    async def _find_personal_connection_memory(
        self, memory_id: int, candidate_memories: list[Memory]
    ) -> Optional[Memory]:
        """
        Find memory with personal connections.

        Args:
            memory_id: ID of reference memory
            candidate_memories: List of candidate memories

        Returns:
            Memory with personal connection or None
        """
        reference_memory = await self.get_memory(memory_id)
        if not reference_memory:
            return None

        # Look for memories in social.person or social.relationship categories
        for candidate in candidate_memories:
            for category in candidate.categories:
                if category.name in ["social.person", "social.relationship"]:
                    return candidate

        return None

    async def get_user_memories(
        self,
        user_id: int,
        limit: int = 20,
        order_by: str = "created_at",
        ascending: bool = False,
    ) -> list[Memory]:
        """Get memories for a user with sorting options.

        Args:
            user_id: User ID to get memories for
            limit: Maximum number of memories to return
            order_by: Field to order by (created_at, importance, updated_at, etc.)
            ascending: Whether to sort in ascending order

        Returns:
            List of Memory instances
        """

        # Handle dynamic column ordering with type safety
        valid_columns = {
            "created_at": Memory.created_at,
            "importance": Memory.importance,
            "updated_at": Memory.updated_at,
            "last_accessed": Memory.last_accessed,
            "access_count": Memory.access_count,
        }
        order_column = valid_columns.get(order_by, Memory.created_at)
        order_func = asc if ascending else desc

        stmt = (
            select(Memory)
            .where(Memory.created_by == user_id)
            .options(selectinload(Memory.categories))
            .order_by(order_func(order_column))
            .limit(limit)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def extract_conversation_context(
        self,
        user_id: int,
        current_message: str,
        context_limit: int = 5,
    ) -> list[MemoryDict]:
        """
        Extract relevant memories for conversation context.

        This method searches for and extracts related memories to provide
        context for ongoing conversations, implementing the CoT phase 4
        context extraction requirement.

        Args:
            user_id: User ID for conversation
            current_message: Current message content for relevance matching
            context_limit: Maximum number of memories to extract

        Returns:
            List of memory contexts with relevance scores
        """
        try:
            # Extract keywords from current message
            current_keywords = self._extract_keywords_from_message(current_message)

            # Get recent memories for this user
            recent_memories = await self.get_user_memories(
                user_id=user_id, limit=20, order_by="created_at", ascending=False
            )

            if not recent_memories:
                return []

            # Score memories for relevance to current conversation
            scored_memories = []
            for memory in recent_memories:
                relevance_score = self._calculate_conversation_relevance(
                    current_message, current_keywords, memory
                )

                if relevance_score > 0.3:  # Minimum relevance threshold
                    scored_memories.append(
                        {
                            "memory_id": memory.id,
                            "simple_content": memory.simple_content,
                            "full_content": memory.full_content,
                            "importance": memory.importance,
                            "categories": [c.name for c in memory.categories],
                            "emotion_label": memory.emotion_label,
                            "vad_scores": {
                                "valence": memory.emotion_valence,
                                "arousal": memory.emotion_arousal,
                                "dominance": memory.emotion_dominance,
                            },
                            "relevance_score": relevance_score,
                            "created_at": memory.created_at.isoformat()
                            if memory.created_at
                            else None,
                            "keywords": memory.keywords or [],
                        }
                    )

            # Sort by relevance and return top results (type-safe sorting)
            scored_memories.sort(
                key=lambda x: float(x["relevance_score"]), reverse=True
            )

            return scored_memories[:context_limit]

        except Exception as e:
            logger.error(f"Failed to extract conversation context: {e}")
            return []

    def _calculate_conversation_relevance(
        self,
        current_message: str,
        current_keywords: list[str],
        memory: Memory,
    ) -> float:
        """
        Calculate relevance score of memory to current conversation.

        Args:
            current_message: Current message content
            current_keywords: Keywords from current message
            memory: Memory to score

        Returns:
            Relevance score (0.0 to 1.0)
        """
        relevance = 0.0

        # Keyword overlap (40% weight)
        memory_keywords = set(memory.keywords or [])
        current_keyword_set = set(current_keywords)
        keyword_overlap = len(memory_keywords.intersection(current_keyword_set))
        if current_keyword_set:
            keyword_relevance = keyword_overlap / len(current_keyword_set)
        else:
            keyword_relevance = 0.0
        relevance += keyword_relevance * 0.4

        # Content similarity (30% weight)
        memory_words = set(memory.full_content.lower().split())
        message_words = set(current_message.lower().split())
        if message_words:
            content_overlap = len(memory_words.intersection(message_words)) / len(
                message_words
            )
            relevance += min(1.0, content_overlap) * 0.3

        # Category relevance (20% weight)
        message_lower = current_message.lower()
        category_relevance = 0.0
        for category in memory.categories:
            if category.name in message_lower:
                category_relevance += 0.2
                break
        relevance += min(1.0, category_relevance)

        # Temporal relevance (10% weight) - more recent is more relevant
        if memory.created_at:
            days_old = (datetime.utcnow() - memory.created_at).days
            temporal_relevance = max(0.0, 1.0 - (days_old / 30))  # Decay over 30 days
            relevance += temporal_relevance * 0.1

        return min(1.0, relevance)


memory_service_factory = MemoryService
