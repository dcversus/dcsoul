"""Comprehensive unit tests for MemoryService.

Tests cover all PRP requirements:
- PRP-005: Enhanced memory with VAD emotions and Zettelkasten
- PRP-006: Memory versioning and relationship management
- PRP-007: Semantic search and vector embeddings
"""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.memory import Category, Memory, MemoryLink
from src.core.types.service_types import (
    SerializedMemory,
)
from src.memory.domain.models import (
    MemorySearchResult,
)
from src.memory.memory.service import (
    MemoryService,
    MemoryUpdateData,
)


@pytest.fixture
async def mock_session():
    """Create a mock AsyncSession for testing."""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.delete = AsyncMock()
    session.add = AsyncMock()
    return session


@pytest.fixture
def memory_service(mock_session):
    """Create MemoryService instance with mocked session."""
    return MemoryService(mock_session)


@pytest.fixture
def sample_category():
    """Create a sample category for testing."""
    return Category(
        id=1,
        name="person",
        domain="social",
        full_path="social.person",
        description="Person memories",
        icon="👤",
    )


@pytest.fixture
def sample_memory():
    """Create a sample memory for testing."""
    return Memory(
        id=1,
        simple_content="Test memory about John",
        full_content="Detailed memory about John Doe who is a software engineer",
        importance=750,
        created_by=12345,
        emotion_valence=0.8,
        emotion_arousal=0.6,
        emotion_dominance=0.7,
        emotion_label="joy",
        keywords=["john", "engineer", "software"],
        tags=["friend", "colleague"],
        context_temporal="2024-01-15",
        context_situational="At work",
        version=1,
        access_count=5,
    )


@pytest.fixture
def sample_memory_link():
    """Create a sample memory link for testing."""
    return MemoryLink(
        id=1,
        from_memory_id=1,
        to_memory_id=2,
        link_type="related",
        strength=0.8,
        context="Both memories discuss work projects",
        created_by=12345,
        auto_generated=False,
    )


class TestMemoryServiceCreation:
    """Test memory creation functionality."""

    @patch("src.core.services.memory_service.redis_service")
    @patch("src.core.services.memory_service.asyncio.create_task")
    async def test_create_memory_basic(
        self, mock_create_task, mock_redis, memory_service, mock_session
    ):
        """Test basic memory creation."""
        # Setup mock response
        mock_session.execute.return_value.scalars.return_value.all.return_value = []
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        # Create memory
        memory = await memory_service.create_memory(
            simple_content="Test memory",
            full_content="Full test content",
            importance=500,
            created_by=12345,
        )

        # Verify memory was created with correct attributes
        assert memory.simple_content == "Test memory"
        assert memory.full_content == "Full test content"
        assert memory.importance == 500
        assert memory.created_by == 12345

        # Verify database operations were called
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

        # Verify embedding generation was triggered
        mock_create_task.assert_called_once()
        mock_redis.get_json.assert_not_called()

    async def test_create_memory_with_categories(
        self, memory_service, mock_session, sample_category
    ):
        """Test memory creation with categories."""
        # Setup mock response for category query
        mock_session.execute.return_value.scalars.return_value.all.return_value = [
            sample_category
        ]
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        memory = await memory_service.create_memory(
            simple_content="Test memory",
            full_content="Full test content",
            importance=500,
            created_by=12345,
            category_ids=[1],
        )

        assert memory.categories == [sample_category]

    async def test_create_memory_with_vad_emotions(self, memory_service, mock_session):
        """Test memory creation with VAD emotions."""
        mock_session.execute.return_value.scalars.return_value.all.return_value = []
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        memory = await memory_service.create_memory(
            simple_content="Happy memory",
            full_content="Detailed happy memory",
            importance=800,
            created_by=12345,
            emotion_valence=0.9,
            emotion_arousal=0.7,
            emotion_dominance=0.8,
            emotion_label="joy",
        )

        assert memory.emotion_valence == 0.9
        assert memory.emotion_arousal == 0.7
        assert memory.emotion_dominance == 0.8
        assert memory.emotion_label == "joy"


class TestMemoryServiceRetrieval:
    """Test memory retrieval functionality."""

    @patch("src.core.services.memory_service.redis_service")
    async def test_get_memory_from_cache(
        self, mock_redis, memory_service, sample_memory
    ):
        """Test retrieving memory from cache."""
        # Setup cached data
        cached_data = {
            "id": 1,
            "simple_content": "Cached memory",
            "full_content": "Full cached content",
            "importance": 600,
            "emotion_valence": 0.5,
            "emotion_arousal": 0.4,
            "emotion_dominance": 0.6,
            "emotion_label": "neutral",
            "keywords": ["test"],
            "tags": ["cached"],
            "context_temporal": "2024-01-01",
            "context_situational": "Test",
            "version": 1,
            "parent_id": None,
            "evolution_triggers": None,
            "created_by": 12345,
            "created_at": "2024-01-01T12:00:00",
            "updated_at": None,
            "last_accessed": "2024-01-01T12:00:00",
            "access_count": 3,
        }
        mock_redis.get_json.return_value = cached_data

        memory = await memory_service.get_memory(1)

        assert memory is not None
        assert memory.id == 1
        assert memory.simple_content == "Cached memory"
        mock_redis.get_json.assert_called_once_with("memory:1")

    @patch("src.core.services.memory_service.redis_service")
    async def test_get_memory_from_database(
        self, mock_redis, memory_service, mock_session, sample_memory
    ):
        """Test retrieving memory from database when not cached."""
        # Setup cache miss
        mock_redis.get_json.return_value = None

        # Setup database response
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_memory
        mock_session.execute.return_value = mock_result
        mock_session.commit.return_value = None

        memory = await memory_service.get_memory(1)

        assert memory == sample_memory
        mock_redis.get_json.assert_called_once_with("memory:1")
        mock_session.execute.assert_called_once()
        mock_session.commit.assert_called_once()  # For updating access stats

    async def test_get_memory_not_found(self, memory_service, mock_session):
        """Test retrieving non-existent memory."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        memory = await memory_service.get_memory(999)

        assert memory is None


class TestMemoryServiceSearch:
    """Test memory search functionality."""

    async def test_search_memories_basic(
        self, memory_service, mock_session, sample_memory
    ):
        """Test basic memory search."""
        # Setup mock response
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        memories = await memory_service.search_memories(user_id=12345, query="test")

        assert len(memories) == 1
        assert memories[0] == sample_memory

    async def test_search_memories_with_filters(
        self, memory_service, mock_session, sample_memory
    ):
        """Test memory search with multiple filters."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        memories = await memory_service.search_memories(
            user_id=12345,
            query="test",
            category_ids=[1, 2],
            min_importance=500,
            max_importance=1000,
            emotion_labels=["joy", "excitement"],
            tags=["friend"],
            limit=10,
            offset=0,
        )

        assert len(memories) == 1
        mock_session.execute.assert_called_once()

    async def test_search_memories_empty_result(self, memory_service, mock_session):
        """Test memory search with no results."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        memories = await memory_service.search_memories(
            user_id=12345, query="nonexistent"
        )

        assert len(memories) == 0


class TestMemoryServiceUpdate:
    """Test memory update functionality."""

    async def test_update_memory_basic(
        self, memory_service, mock_session, sample_memory
    ):
        """Test basic memory update."""
        # Setup get_memory mock
        memory_service.get_memory = AsyncMock(return_value=sample_memory)
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        updates = MemoryUpdateData(
            simple_content="Updated content",
            importance=800,
        )

        updated_memory = await memory_service.update_memory(1, updates)

        assert updated_memory.simple_content == "Updated content"
        assert updated_memory.importance == 800
        mock_session.commit.assert_called_once()

    async def test_update_memory_not_found(self, memory_service, mock_session):
        """Test updating non-existent memory."""
        memory_service.get_memory = AsyncMock(return_value=None)

        updates = MemoryUpdateData(simple_content="Updated content")

        result = await memory_service.update_memory(999, updates)

        assert result is None
        mock_session.commit.assert_not_called()

    async def test_update_memory_all_fields(
        self, memory_service, mock_session, sample_memory
    ):
        """Test updating all memory fields."""
        memory_service.get_memory = AsyncMock(return_value=sample_memory)
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        updates = MemoryUpdateData(
            simple_content="Updated simple",
            full_content="Updated full content",
            importance=900,
            emotion_valence=0.9,
            emotion_arousal=0.8,
            emotion_dominance=0.7,
            emotion_label="excitement",
            keywords=["new", "keywords"],
            tags=["updated"],
            context_temporal="2024-12-01",
            context_situational="New situation",
        )

        updated_memory = await memory_service.update_memory(1, updates)

        assert updated_memory.simple_content == "Updated simple"
        assert updated_memory.full_content == "Updated full content"
        assert updated_memory.importance == 900
        assert updated_memory.emotion_valence == 0.9
        assert updated_memory.emotion_label == "excitement"


class TestMemoryServiceDeletion:
    """Test memory deletion functionality."""

    @patch("src.core.services.memory_service.redis_service")
    async def test_delete_memory_success(
        self, mock_redis, memory_service, mock_session, sample_memory
    ):
        """Test successful memory deletion."""
        memory_service.get_memory = AsyncMock(return_value=sample_memory)
        mock_session.commit.return_value = None

        result = await memory_service.delete_memory(1)

        assert result is True
        mock_session.delete.assert_called_once_with(sample_memory)
        mock_session.commit.assert_called_once()

    async def test_delete_memory_not_found(self, memory_service, mock_session):
        """Test deleting non-existent memory."""
        memory_service.get_memory = AsyncMock(return_value=None)

        result = await memory_service.delete_memory(999)

        assert result is False
        mock_session.delete.assert_not_called()
        mock_session.commit.assert_not_called()


class TestMemoryServiceLinks:
    """Test memory link functionality."""

    async def test_create_memory_link(self, memory_service, mock_session):
        """Test creating a memory link."""
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        link = await memory_service.create_memory_link(
            from_memory_id=1,
            to_memory_id=2,
            link_type="related",
            strength=0.8,
            context="Test context",
            created_by=12345,
        )

        assert link.from_memory_id == 1
        assert link.to_memory_id == 2
        assert link.link_type == "related"
        assert link.strength == 0.8
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    async def test_get_linked_memories_both_directions(
        self, memory_service, sample_memory, sample_memory_link
    ):
        """Test getting linked memories in both directions."""
        # Setup memory with links
        sample_memory.outgoing_links = [sample_memory_link]
        sample_memory.incoming_links = []
        memory_service.get_memory = AsyncMock(return_value=sample_memory)

        # Setup database query for linked memories
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        memory_service.session.execute.return_value = mock_result

        linked_memories = await memory_service.get_linked_memories(1, direction="both")

        assert isinstance(linked_memories, list)

    async def test_get_linked_memories_outgoing_only(
        self, memory_service, sample_memory, sample_memory_link
    ):
        """Test getting only outgoing linked memories."""
        sample_memory.outgoing_links = [sample_memory_link]
        sample_memory.incoming_links = []
        memory_service.get_memory = AsyncMock(return_value=sample_memory)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        memory_service.session.execute.return_value = mock_result

        linked_memories = await memory_service.get_linked_memories(
            1, direction="outgoing"
        )

        assert isinstance(linked_memories, list)


class TestMemoryServiceVersioning:
    """Test memory versioning functionality."""

    @patch("src.core.services.memory_service.get_llm_service")
    async def test_create_memory_version(
        self, mock_get_llm, memory_service, mock_session, sample_memory
    ):
        """Test creating a new memory version."""
        # Setup mocks
        mock_llm_service = AsyncMock()
        mock_llm_service.compact_memory.return_value = "Compacted content"
        mock_get_llm.return_value = mock_llm_service

        memory_service.get_memory = AsyncMock(return_value=sample_memory)

        # Setup category query mock
        mock_session.execute.return_value.scalars.return_value.all.return_value = []
        mock_session.commit.return_value = None
        mock_session.refresh.return_value = None

        new_version = await memory_service.create_memory_version(
            memory_id=1,
            new_full_content="Updated full content",
            created_by=12345,
        )

        assert new_version.version == 2  # Original version + 1
        assert new_version.parent_id == 1  # Original ID as parent
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()

    async def test_get_memory_versions(
        self, memory_service, mock_session, sample_memory
    ):
        """Test getting all versions of a memory."""
        memory_service.get_memory = AsyncMock(return_value=sample_memory)

        # Setup mock response for version query
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        versions = await memory_service.get_memory_versions(1)

        assert isinstance(versions, list)
        mock_session.execute.assert_called_once()


class TestMemoryServiceSerialization:
    """Test memory serialization and deserialization."""

    def test_serialize_memory(self, memory_service, sample_memory):
        """Test memory serialization to dataclass."""
        # Convert memory to proper datetime for testing
        sample_memory.created_at = datetime(2024, 1, 1, 12, 0, 0)
        sample_memory.updated_at = datetime(2024, 1, 2, 12, 0, 0)
        sample_memory.last_accessed = datetime(2024, 1, 3, 12, 0, 0)

        serialized = memory_service._serialize_memory(sample_memory)

        assert isinstance(serialized, SerializedMemory)
        assert serialized.id == 1
        assert serialized.simple_content == "Test memory about John"
        assert serialized.importance == 750
        assert serialized.emotion_label == "joy"

    def test_deserialize_memory_from_dict(self, memory_service):
        """Test memory deserialization from dictionary."""
        data = {
            "id": 1,
            "simple_content": "Test memory",
            "full_content": "Full test content",
            "importance": 500,
            "emotion_valence": 0.5,
            "emotion_arousal": 0.4,
            "emotion_dominance": 0.6,
            "emotion_label": "neutral",
            "keywords": ["test"],
            "tags": ["memory"],
            "context_temporal": "2024-01-01",
            "context_situational": "Test",
            "version": 1,
            "parent_id": None,
            "evolution_triggers": None,
            "created_by": 12345,
            "created_at": "2024-01-01T12:00:00",
            "updated_at": None,
            "last_accessed": "2024-01-01T12:00:00",
            "access_count": 3,
        }

        memory = memory_service._deserialize_memory(data)

        assert memory.id == 1
        assert memory.simple_content == "Test memory"
        assert memory.importance == 500
        assert memory.emotion_valence == 0.5
        assert memory.emotion_label == "neutral"

    def test_deserialize_memory_from_dataclass(self, memory_service):
        """Test memory deserialization from SerializedMemory."""
        serialized = SerializedMemory(
            id=1,
            simple_content="Test memory",
            full_content="Full test content",
            importance=500,
            emotion_valence=0.5,
            emotion_arousal=0.4,
            emotion_dominance=0.6,
            emotion_label="neutral",
            keywords=["test"],
            tags=["memory"],
            context_temporal="2024-01-01",
            context_situational="Test",
            version=1,
            parent_id=None,
            evolution_triggers=None,
            created_by=12345,
            created_at="2024-01-01T12:00:00",
            updated_at=None,
            last_accessed="2024-01-01T12:00:00",
            access_count=3,
        )

        memory = memory_service._deserialize_memory(serialized)

        assert memory.id == 1
        assert memory.simple_content == "Test memory"
        assert memory.importance == 500


class TestMemoryServiceSpecializedRetrieval:
    """Test specialized retrieval tools."""

    async def test_get_all_friends(self, memory_service, mock_session, sample_memory):
        """Test retrieving all person-category memories."""
        # Setup mock response
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        friends = await memory_service.get_all_friends(12345)

        assert len(friends) == 1
        assert friends[0].id == 1
        assert friends[0].name == "Unknown"  # Default when extraction fails

    async def test_get_panic_attacks(self, memory_service, mock_session, sample_memory):
        """Test retrieving panic attack memories."""
        # Modify sample memory to match panic criteria
        sample_memory.simple_content = "Panic attack at work"

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        panic_attacks = await memory_service.get_panic_attacks(12345)

        assert len(panic_attacks) == 1
        assert panic_attacks[0].id == 1
        assert "panic" in panic_attacks[0].summary.lower()

    async def test_get_interests(self, memory_service, mock_session, sample_memory):
        """Test retrieving interest memories."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        interests = await memory_service.get_interests(12345)

        assert len(interests) == 1
        assert interests[0].id == 1
        assert interests[0].interest == "Test memory about John"[:50] + "..."

    async def test_search_by_person(self, memory_service):
        """Test searching memories by person name."""
        # Mock semantic search
        mock_results = [
            MemorySearchResult(
                id=1,
                simple_content="Memory about John Doe",
                importance=750,
                categories=["social.person"],
                emotion_label="neutral",
                created_at="2024-01-01T12:00:00",
            )
        ]
        memory_service.semantic_search = AsyncMock(return_value=mock_results)

        results = await memory_service.search_by_person(12345, "John")

        assert len(results) == 1
        assert "john" in results[0].simple_content.lower()

    async def test_search_by_emotion(self, memory_service):
        """Test searching memories by emotion."""
        memory_service.semantic_search = AsyncMock(return_value=[])

        results = await memory_service.search_by_emotion(12345, "joy")

        assert isinstance(results, list)
        memory_service.semantic_search.assert_called_once()


class TestMemoryServiceEmbeddings:
    """Test embedding functionality."""

    @patch("src.core.services.memory_service.get_embedding_model")
    async def test_create_embedding_success(self, mock_get_model, memory_service):
        """Test successful embedding creation."""
        mock_model = MagicMock()
        mock_model.encode.return_value = MagicMock()
        mock_model.encode.return_value.tolist.return_value = [0.1, 0.2, 0.3]
        mock_get_model.return_value = mock_model

        embedding = await memory_service.create_embedding("test text")

        assert embedding == [0.1, 0.2, 0.3]
        mock_model.encode.assert_called_once_with("test text")

    @patch("src.core.services.memory_service.get_embedding_model")
    async def test_create_embedding_no_model(self, mock_get_model, memory_service):
        """Test embedding creation when model is unavailable."""
        mock_get_model.return_value = None

        embedding = await memory_service.create_embedding("test text")

        assert embedding is None

    async def test_fallback_semantic_search(
        self, memory_service, mock_session, sample_memory
    ):
        """Test fallback semantic search using text matching."""
        # Setup mock response
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_memory]
        mock_session.execute.return_value = mock_result

        results = await memory_service._fallback_semantic_search(
            query="test",
            user_id=12345,
            categories=None,
            min_importance=0,
            limit=10,
        )

        assert len(results) == 1
        assert results[0].id == 1


class TestMemoryServiceCategories:
    """Test category management functionality."""

    async def test_get_category_by_path(
        self, memory_service, mock_session, sample_category
    ):
        """Test getting category by full path."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_category
        mock_session.execute.return_value = mock_result

        category = await memory_service.get_category("social.person")

        assert category == sample_category
        assert category.full_path == "social.person"

    async def test_get_category_not_found(self, memory_service, mock_session):
        """Test getting non-existent category."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        category = await memory_service.get_category("nonexistent.path")

        assert category is None

    async def test_get_categories_by_domain(
        self, memory_service, mock_session, sample_category
    ):
        """Test getting categories by domain."""
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [sample_category]
        mock_session.execute.return_value = mock_result

        categories = await memory_service.get_categories_by_domain("social")

        assert len(categories) == 1
        assert categories[0] == sample_category
        assert categories[0].domain == "social"


class TestMemoryServiceEdgeCases:
    """Test edge cases and error handling."""

    def test_extract_person_name_with_name_field(self, memory_service):
        """Test person name extraction when name field exists."""
        content = "Name: John Doe\nDescription: A software engineer"
        name = memory_service._extract_person_name(content)
        assert name == "John Doe"

    def test_extract_person_name_fallback(self, memory_service):
        """Test person name extraction fallback."""
        content = "John Doe is a software engineer"
        name = memory_service._extract_person_name(content)
        assert name == "John"

    def test_extract_person_name_unknown(self, memory_service):
        """Test person name extraction when no name found."""
        content = "some content without proper names"
        name = memory_service._extract_person_name(content)
        assert name == "Unknown"

    def test_extract_interest_name_with_keyword(self, memory_service):
        """Test interest name extraction with keyword."""
        content = "Interest: Photography\nDescription: Taking photos"
        interest = memory_service._extract_interest_name(content)
        assert interest == "Photography"

    def test_extract_interest_name_fallback(self, memory_service):
        """Test interest name extraction fallback."""
        content = "This is a long description of an interest that should be truncated"
        interest = memory_service._extract_interest_name(content)
        assert interest == "This is a long description of an interest that sho..."
        assert interest.endswith("...")

    async def test_invalidate_cache_method_exists(self, memory_service):
        """Test that invalidate_cache method exists and is callable."""
        # This is a placeholder method - should not raise errors
        await memory_service._invalidate_cache(12345)
        # Method should complete without errors
        assert True
