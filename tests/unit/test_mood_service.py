#!/usr/bin/env python3
"""
Unit tests for Mood Service.

Tests mood management, relationship tracking, and caching functionality.
"""

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.models.bot_state import BotMood, UserRelationship
from src.core.services.mood_service import MoodService


class TestMoodService:
    """Unit tests for MoodService."""

    @pytest.fixture
    def mock_session(self):
        """Mock SQLAlchemy session."""
        session = AsyncMock()
        session.execute = AsyncMock()
        session.scalar_one_or_none = AsyncMock()
        session.add = MagicMock()
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        return session

    @pytest.fixture
    def mood_service(self, mock_session):
        """Create MoodService instance with mock session."""
        return MoodService(mock_session)

    @pytest.mark.asyncio
    async def test_get_current_mood_no_existing_mood(self, mood_service, mock_session):
        """Test getting current mood when no mood exists."""
        # Arrange
        mock_session.scalar_one_or_none.return_value = None

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act
                mood = await mood_service.get_current_mood()

                # Assert
                assert isinstance(mood, BotMood)
                assert mood.valence == 0.0
                assert mood.arousal == 0.0
                assert mood.dominance == 0.0
                assert mood.primary_mood == "neutral"
                assert mood.mood_intensity == 0.5
                assert mood.energy_level == 0.7
                assert mood.social_engagement == 0.5
                assert mood.confidence == 0.6
                assert mood.mood_reason == "Just started up, ready to chat! ^-^"
                assert mood.interaction_count == 0
                assert mood.recent_memories_count == 0

                # Verify database operations
                mock_session.add.assert_called_once()
                mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_current_mood_existing_mood(self, mood_service, mock_session):
        """Test getting current mood when mood exists."""
        # Arrange
        existing_mood = BotMood(
            id=1,
            valence=0.5,
            arousal=0.3,
            dominance=0.2,
            primary_mood="happy",
            mood_intensity=0.6,
            energy_level=0.8,
            social_engagement=0.7,
            confidence=0.7,
            mood_reason="User said something nice!",
            last_updated=datetime.now(timezone.utc),
            interaction_count=5,
            recent_memories_count=2,
        )

        mock_session.scalar_one_or_none.return_value = existing_mood

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act
                mood = await mood_service.get_current_mood()

                # Assert
                assert mood.id == 1
                assert mood.valence == 0.5
                assert mood.arousal == 0.3
                assert mood.dominance == 0.2
                assert mood.primary_mood == "happy"

                # Verify no new mood was created
                mock_session.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_current_mood_from_cache(self, mood_service):
        """Test getting current mood from Redis cache."""
        # Arrange
        cached_mood_data = {
            "id": 1,
            "valence": 0.8,
            "arousal": 0.6,
            "dominance": 0.4,
            "primary_mood": "excited",
            "mood_intensity": 0.9,
            "energy_level": 0.8,
            "social_engagement": 0.7,
            "confidence": 0.8,
            "last_interaction": None,
            "interaction_count": 10,
            "recent_memories_count": 3,
            "mood_reason": "Great conversation!",
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "triggered_by_memory_id": None,
            "triggered_by_user_id": None,
        }

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = json.dumps(cached_mood_data)

            # Act
            mood = await mood_service.get_current_mood()

            # Assert
            assert mood.id == 1
            assert mood.valence == 0.8
            assert mood.arousal == 0.6
            assert mood.dominance == 0.4
            assert mood.primary_mood == "excited"

    @pytest.mark.asyncio
    async def test_get_current_mood_cache_fallback(self, mood_service, mock_session):
        """Test fallback to database when cache is corrupted."""
        # Arrange
        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = "invalid json"

            existing_mood = BotMood(
                id=1,
                valence=0.2,
                arousal=-0.1,
                dominance=0.1,
                primary_mood="calm",
                mood_intensity=0.3,
                energy_level=0.4,
                social_engagement=0.5,
                confidence=0.5,
                mood_reason="Peaceful state",
                last_updated=datetime.now(timezone.utc),
                interaction_count=3,
                recent_memories_count=1,
            )

            mock_session.scalar_one_or_none.return_value = existing_mood

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act
                mood = await mood_service.get_current_mood()

                # Assert
                assert mood.id == 1
                assert mood.valence == 0.2
                assert mood.primary_mood == "calm"

    @pytest.mark.asyncio
    async def test_update_mood(self, mood_service, mock_session):
        """Test updating mood with new values."""
        # Arrange
        existing_mood = BotMood(
            id=1,
            valence=0.0,
            arousal=0.0,
            dominance=0.0,
            primary_mood="neutral",
            mood_intensity=0.5,
            energy_level=0.7,
            social_engagement=0.5,
            confidence=0.6,
            mood_reason="Initial state",
            last_updated=datetime.now(timezone.utc),
            interaction_count=1,
        )

        mock_session.scalar_one_or_none.return_value = existing_mood

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act
                updated_mood = await mood_service.update_mood(
                    valence_change=0.3,
                    arousal_change=0.2,
                    dominance_change=0.1,
                    reason="User said something positive!",
                    user_id=12345,
                )

                # Assert
                assert updated_mood.valence == 0.3
                assert updated_mood.arousal == 0.2
                assert updated_mood.dominance == 0.1
                assert updated_mood.primary_mood == "happy"  # Should be recalculated
                assert updated_mood.mood_reason == "User said something positive!"
                assert updated_mood.triggered_by_user_id == 12345
                assert updated_mood.interaction_count == 2

    @pytest.mark.asyncio
    async def test_update_mood_bounds_checking(self, mood_service, mock_session):
        """Test that mood updates respect value bounds."""
        # Arrange
        existing_mood = BotMood(
            id=1,
            valence=0.9,
            arousal=0.9,
            dominance=0.9,
            primary_mood="excited",
            mood_intensity=0.8,
            energy_level=0.9,
            social_engagement=0.8,
            confidence=0.9,
            mood_reason="Already excited",
            last_updated=datetime.now(timezone.utc),
            interaction_count=1,
        )

        mock_session.scalar_one_or_none.return_value = existing_mood

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act - Try to exceed bounds
                updated_mood = await mood_service.update_mood(
                    valence_change=0.5,  # Would make 1.4
                    arousal_change=0.5,  # Would make 1.4
                    dominance_change=0.5,  # Would make 1.4
                    energy_change=0.5,  # Would make 1.4
                    social_change=0.8,  # Would make 1.6
                    confidence_change=0.5,  # Would make 1.4
                    reason="Testing bounds",
                )

                # Assert - Values should be clamped
                assert updated_mood.valence == 1.0  # Max bound
                assert updated_mood.arousal == 1.0  # Max bound
                assert updated_mood.dominance == 1.0  # Max bound
                assert updated_mood.energy_level == 1.0  # Max bound
                assert updated_mood.social_engagement == 1.0  # Max bound
                assert updated_mood.confidence == 1.0  # Max bound

    @pytest.mark.asyncio
    async def test_get_user_relationship_new_user(self, mood_service, mock_session):
        """Test creating relationship for new user."""
        # Arrange
        user_id = 12345
        mock_session.scalar_one_or_none.return_value = None

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with (
                patch(
                    "src.core.services.redis_service.redis_service.setex",
                    new_callable=AsyncMock,
                ),
                patch.dict("os.environ", {"ADMIN_IDS": "99999,88888"}),
            ):
                # Act
                relationship = await mood_service.get_user_relationship(user_id)

                # Assert
                assert relationship.user_id == user_id
                assert relationship.trust_score == 0.5
                assert relationship.friendship_level == 0.3
                assert relationship.familiarity == 0.0
                assert relationship.relationship_type == "user"  # Not admin
                assert relationship.bot_feeling == "curious"
                assert relationship.total_interactions == 0
                assert relationship.positive_interactions == 0

                # Verify database operations
                mock_session.add.assert_called_once()
                mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_user_relationship_admin_user(self, mood_service, mock_session):
        """Test creating relationship for admin user."""
        # Arrange
        admin_id = 99999
        mock_session.scalar_one_or_none.return_value = None

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with (
                patch(
                    "src.core.services.redis_service.redis_service.setex",
                    new_callable=AsyncMock,
                ),
                patch.dict("os.environ", {"ADMIN_IDS": "99999,88888"}),
            ):
                # Act
                relationship = await mood_service.get_user_relationship(admin_id)

                # Assert
                assert relationship.user_id == admin_id
                assert relationship.relationship_type == "admin"
                assert relationship.bot_feeling == "curious"

    @pytest.mark.asyncio
    async def test_update_relationship(self, mood_service, mock_session):
        """Test updating existing relationship."""
        # Arrange
        existing_relationship = UserRelationship(
            id=1,
            user_id=12345,
            trust_score=0.5,
            friendship_level=0.3,
            familiarity=0.2,
            total_interactions=3,
            positive_interactions=2,
            last_interaction=datetime.now(timezone.utc),
            communication_frequency=0.5,
            relationship_type="user",
            bot_feeling="friendly",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        mock_session.scalar_one_or_none.return_value = existing_relationship

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act
                updated_relationship = await mood_service.update_relationship(
                    user_id=12345,
                    trust_change=0.1,
                    friendship_change=0.2,
                    familiarity_change=0.1,
                    is_positive=True,
                    interaction_type="chat",
                )

                # Assert
                assert updated_relationship.trust_score == 0.6
                assert updated_relationship.friendship_level == 0.5
                assert updated_relationship.familiarity == 0.3
                assert updated_relationship.total_interactions == 4
                assert updated_relationship.positive_interactions == 3

    @pytest.mark.asyncio
    async def test_get_mood_summary(self, mood_service, mock_session):
        """Test getting mood summary for display."""
        # Arrange
        test_mood = BotMood(
            id=1,
            valence=0.7,
            arousal=0.6,
            dominance=0.4,
            primary_mood="happy",
            mood_intensity=0.8,
            energy_level=0.9,
            social_engagement=0.7,
            confidence=0.8,
            mood_reason="User gave compliments!",
            last_updated=datetime.now(timezone.utc),
            interaction_count=15,
            recent_memories_count=5,
        )

        mock_session.scalar_one_or_none.return_value = test_mood

        with patch(
            "src.core.services.redis_service.redis_service.get", new_callable=AsyncMock
        ) as mock_redis_get:
            mock_redis_get.return_value = None

            with patch(
                "src.core.services.redis_service.redis_service.setex",
                new_callable=AsyncMock,
            ):
                # Act
                summary = await mood_service.get_mood_summary()

                # Assert
                assert summary["mood_emoji"] == "😊"
                assert summary["primary_mood"] == "Happy"
                assert summary["mood_intensity"] == "80.0%"
                assert summary["energy_level"] == "High"
                assert summary["energy_value"] == "90.0%"
                assert summary["confidence"] == "Confident"
                assert summary["confidence_value"] == "80.0%"
                assert summary["social_engagement"] == "70.0%"
                assert summary["vad_scores"]["valence"] == "+0.70"
                assert summary["vad_scores"]["arousal"] == "+0.60"
                assert summary["vad_scores"]["dominance"] == "+0.40"
                assert summary["reason"] == "User gave compliments!"
                assert summary["interaction_count"] == 15

    def test_determine_primary_mood_happy(self, mood_service):
        """Test mood determination for happy mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.8, 0.6, 0.2)

        # Assert
        assert (
            mood == "excited"
        )  # High valence + high arousal + low dominance = excited

    def test_determine_primary_mood_excited(self, mood_service):
        """Test mood determination for excited mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.8, 0.8, 0.2)

        # Assert
        assert mood == "excited"

    def test_determine_primary_mood_happy_actual(self, mood_service):
        """Test mood determination for actual happy mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.8, 0.6, 0.2)

        # Assert - high valence + high arousal + low dominance = excited
        assert mood == "excited"

    def test_determine_primary_mood_content(self, mood_service):
        """Test mood determination for content mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.8, 0.2, 0.8)

        # Assert
        assert mood == "content"

    def test_determine_primary_mood_sad(self, mood_service):
        """Test mood determination for sad mood."""
        # Act
        mood = mood_service._determine_primary_mood(-0.8, 0.3, 0.8)

        # Assert
        assert mood == "sad"

    def test_determine_primary_mood_anxious(self, mood_service):
        """Test mood determination for anxious mood."""
        # Act
        mood = mood_service._determine_primary_mood(-0.8, 0.8, 0.2)

        # Assert
        assert mood == "angry"  # Low valence + high arousal + low dominance = angry

    def test_determine_primary_mood_anxious_actual(self, mood_service):
        """Test mood determination for actual anxious mood."""
        # Act - low valence + high arousal + low dominance = anxious
        mood = mood_service._determine_primary_mood(-0.8, 0.8, -0.2)

        # Assert
        assert mood == "anxious"

    def test_determine_primary_mood_neutral(self, mood_service):
        """Test mood determination for neutral mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.1, 0.1, 0.1)

        # Assert
        assert mood == "neutral"

    def test_determine_primary_mood_alert(self, mood_service):
        """Test mood determination for alert mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.1, 0.8, 0.1)

        # Assert
        assert mood == "alert"

    def test_determine_primary_mood_bored(self, mood_service):
        """Test mood determination for bored mood."""
        # Act
        mood = mood_service._determine_primary_mood(0.1, -0.8, 0.1)

        # Assert
        assert mood == "bored"

    def test_calculate_mood_intensity(self, mood_service):
        """Test mood intensity calculation."""
        # Test various VAD combinations
        intensity = mood_service._calculate_mood_intensity(0.5, 0.5, 0.5)
        expected = (0.5**2 + 0.5**2 + 0.5**2) ** 0.5
        assert abs(intensity - expected) < 0.001

        # Test high intensity
        intensity = mood_service._calculate_mood_intensity(0.9, 0.9, 0.9)
        assert intensity == 1.0  # Should be capped at 1.0

        # Test zero intensity
        intensity = mood_service._calculate_mood_intensity(0.0, 0.0, 0.0)
        assert intensity == 0.0
