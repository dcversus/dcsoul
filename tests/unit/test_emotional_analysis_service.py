#!/usr/bin/env python3
"""
Unit tests for Emotional Analysis Service.

Tests VAD emotion extraction, memory analysis, mood impact calculation,
and response decision making.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.services.emotional_analysis_service import EmotionalAnalysisService


class TestEmotionalAnalysisService:
    """Unit tests for EmotionalAnalysisService."""

    @pytest.fixture
    def mock_llm_service(self):
        """Mock LLM service."""
        llm_service = MagicMock()
        llm_service.client.chat.completions.create = AsyncMock()
        return llm_service

    @pytest.fixture
    def emotional_service(self, mock_llm_service):
        """Create EmotionalAnalysisService instance with mocked LLM."""
        with patch(
            "src.core.services.emotional_analysis_service.get_llm_service"
        ) as mock_get:
            mock_get.return_value = mock_llm_service
            return EmotionalAnalysisService()

    @pytest.mark.asyncio
    async def test_analyze_message_emotionally_positive_message(
        self, emotional_service, mock_llm_service
    ):
        """Test analyzing a positive message."""
        # Arrange
        message = "I love this! Amazing work! Thank you so much! 🎉"
        user_id = 12345
        is_admin = False

        mock_llm_service.client.chat.completions.create.return_value.choices[
            0
        ].message.content = json.dumps(
            {
                "valence": 0.8,
                "arousal": 0.7,
                "dominance": 0.3,
                "confidence": 0.9,
                "primary_emotion": "joy",
            }
        )

        # Act
        result = await emotional_service.analyze_message_emotionally(
            message, user_id, is_admin
        )

        # Assert
        assert result["message"] == message
        assert result["user_id"] == user_id
        assert result["should_create_memory"] is True  # High emotional content
        assert result["should_respond"] is True

        # Check VAD scores
        vad_scores = result["cot_1_initial"]["vad_scores"]
        assert vad_scores["valence"] == 0.8
        assert vad_scores["arousal"] == 0.7
        assert vad_scores["dominance"] == 0.3

        # Check emotional classification
        assert result["cot_1_initial"]["emotional_valence"] == 0.8
        assert result["cot_1_initial"]["emotional_arousal"] == 0.7
        assert result["cot_1_initial"]["emotional_dominance"] == 0.3

        # Check memory decision
        memory_decision = result["cot_2_memory"]
        assert memory_decision["should_memorize"] is True
        assert (
            memory_decision["importance_score"] > 500
        )  # Should be high for emotional content

        # Check mood adjustment
        mood_adjustments = result["cot_3_mood"]
        final_adjustments = mood_adjustments["final_adjustments"]
        assert final_adjustments["valence_delta"] > 0  # Should be positive impact

        # Check response decision
        response_decision = result["cot_4_response"]
        assert response_decision["should_respond"] is True
        assert (
            "enthusiastic" in response_decision["tone_modifier"]
            or "excited" in response_decision["tone_modifier"]
        )

        # Check immediate feedback
        assert result["immediate_feedback"] is not None

    @pytest.mark.asyncio
    async def test_analyze_message_emotionally_negative_message(
        self, emotional_service, mock_llm_service
    ):
        """Test analyzing a negative message."""
        # Arrange
        message = "This is terrible and frustrating. I hate this!"
        user_id = 12345
        is_admin = False

        mock_llm_service.client.chat.completions.create.return_value.choices[
            0
        ].message.content = json.dumps(
            {
                "valence": -0.7,
                "arousal": 0.6,
                "dominance": -0.2,
                "confidence": 0.8,
                "primary_emotion": "anger",
            }
        )

        # Act
        result = await emotional_service.analyze_message_emotionally(
            message, user_id, is_admin
        )

        # Assert
        assert result["should_create_memory"] is True  # High emotional content
        assert result["should_respond"] is True

        # Check VAD scores
        vad_scores = result["cot_1_initial"]["vad_scores"]
        assert vad_scores["valence"] == -0.7
        assert vad_scores["arousal"] == 0.6
        assert vad_scores["dominance"] == -0.2

        # Check mood adjustment
        mood_adjustments = result["cot_3_mood"]
        final_adjustments = mood_adjustments["final_adjustments"]
        assert final_adjustments["valence_delta"] < 0  # Should be negative impact

        # Check response decision
        response_decision = result["cot_4_response"]
        assert (
            "supportive" in response_decision["tone_modifier"]
            or "caring" in response_decision["tone_modifier"]
        )

    @pytest.mark.asyncio
    async def test_analyze_message_emotionally_admin_bias(
        self, emotional_service, mock_llm_service
    ):
        """Test admin bias in emotional analysis."""
        # Arrange
        message = "This is okay"
        user_id = 12345
        is_admin = True

        mock_llm_service.client.chat.completions.create.return_value.choices[
            0
        ].message.content = json.dumps(
            {
                "valence": 0.0,
                "arousal": 0.0,
                "dominance": 0.0,
                "confidence": 0.7,
                "primary_emotion": "neutral",
            }
        )

        # Act
        result = await emotional_service.analyze_message_emotionally(
            message, user_id, is_admin
        )

        # Assert - Admin bias should be applied
        vad_scores = result["cot_1_initial"]["vad_scores"]
        assert vad_scores["valence"] >= 0.1  # Admin bias applied

        # Admin messages should always be memorized with high importance
        memory_decision = result["cot_2_memory"]
        assert memory_decision["should_memorize"] is True
        assert memory_decision["importance_score"] >= 2000

    @pytest.mark.asyncio
    async def test_analyze_message_emotionally_llm_fallback(
        self, emotional_service, mock_llm_service
    ):
        """Test fallback to heuristics when LLM fails."""
        # Arrange
        message = "This is amazing! I love it!"
        user_id = 12345
        is_admin = False

        # Make LLM fail
        mock_llm_service.client.chat.completions.create.side_effect = Exception(
            "LLM failed"
        )

        # Act
        result = await emotional_service.analyze_message_emotionally(
            message, user_id, is_admin
        )

        # Assert - Should fallback to heuristics
        assert result["message"] == message
        assert result["user_id"] == user_id

        # Should still extract emotions from heuristics
        vad_scores = result["cot_1_initial"]["vad_scores"]
        assert vad_scores["valence"] > 0  # Should detect positive words
        assert vad_scores["arousal"] > 0  # Should detect exclamation marks

    @pytest.mark.asyncio
    async def test_analyze_message_emotionally_complete_failure(
        self, emotional_service, mock_llm_service
    ):
        """Test complete analysis failure fallback."""
        # Arrange
        message = "Test message"
        user_id = 12345
        is_admin = False

        # Make LLM fail and mock heuristics to also fail
        mock_llm_service.client.chat.completions.create.side_effect = Exception(
            "LLM failed"
        )

        with patch.object(
            emotional_service, "_extract_vad_emotions_heuristics"
        ) as mock_heuristics:
            mock_heuristics.side_effect = Exception("Heuristics failed")

            # Act
            result = await emotional_service.analyze_message_emotionally(
                message, user_id, is_admin
            )

            # Assert - Should return safe fallback
            assert result["message"] == message
            assert result["user_id"] == user_id
            assert result["should_create_memory"] is False
            assert result["should_respond"] is True
            assert result["tone_modifier"] == "neutral"
            assert result["immediate_feedback"] == "I noted that message."

    @pytest.mark.asyncio
    async def test_extract_vad_emotions_with_json_parsing_error(
        self, emotional_service, mock_llm_service
    ):
        """Test VAD extraction when LLM returns invalid JSON."""
        # Arrange
        message = "Test message"
        is_admin = False

        mock_llm_service.client.chat.completions.create.return_value.choices[
            0
        ].message.content = "This is not valid JSON"

        # Act
        result = await emotional_service._extract_vad_emotions(message, is_admin)

        # Assert - Should fall back to heuristics
        assert isinstance(result, dict)
        assert "valence" in result
        assert "arousal" in result
        assert "dominance" in result

    @pytest.mark.asyncio
    async def test_analyze_memory_needs_personal_info(self, emotional_service):
        """Test memory analysis for personal information."""
        # Arrange
        message = "My name is John and I work as a software engineer in New York"
        vad_scores = {"valence": 0.3, "arousal": 0.2, "dominance": 0.4}
        is_admin = False

        # Act
        result = await emotional_service._analyze_memory_needs(
            message, vad_scores, is_admin
        )

        # Assert
        assert result["should_memorize"] is True
        assert "name" in result["simple_content"]
        assert result["importance_score"] > 100  # Personal info should be important
        assert "social.person" in result["categories"]

    @pytest.mark.asyncio
    async def test_analyze_memory_needs_life_event(self, emotional_service):
        """Test memory analysis for important life events."""
        # Arrange
        message = "I just got promoted to Senior Developer!"
        vad_scores = {"valence": 0.8, "arousal": 0.7, "dominance": 0.5}
        is_admin = False

        # Act
        result = await emotional_service._analyze_memory_needs(
            message, vad_scores, is_admin
        )

        # Assert
        assert result["should_memorize"] is True
        assert result["importance_score"] > 1000  # Life events are very important
        assert "career.work" in result["categories"]

    @pytest.mark.asyncio
    async def test_analyze_memory_needs_casual_chat(self, emotional_service):
        """Test memory analysis for casual conversation."""
        # Arrange
        message = "Hello, how are you today?"
        vad_scores = {"valence": 0.1, "arousal": 0.0, "dominance": 0.0}
        is_admin = False

        # Act
        result = await emotional_service._analyze_memory_needs(
            message, vad_scores, is_admin
        )

        # Assert
        assert result["should_memorize"] is False
        assert result["importance_score"] < 200  # Casual chat is low priority

    @pytest.mark.asyncio
    async def test_calculate_mood_impact_positive(self, emotional_service):
        """Test mood impact calculation for positive message."""
        # Arrange
        vad_scores = {"valence": 0.8, "arousal": 0.6, "dominance": 0.4}
        is_admin = False

        # Act
        result = await emotional_service._calculate_mood_impact(vad_scores, is_admin)

        # Assert
        assert result["mood_impact"] == "positive"
        final_adjustments = result["final_adjustments"]
        assert final_adjustments["valence_delta"] > 0
        assert final_adjustments["arousal_delta"] > 0
        assert final_adjustments["dominance_delta"] > 0

    @pytest.mark.asyncio
    async def test_calculate_mood_impact_admin_protection(self, emotional_service):
        """Test mood impact admin protection."""
        # Arrange
        vad_scores = {
            "valence": -0.8,
            "arousal": 0.6,
            "dominance": 0.1,
        }  # Strong negative
        is_admin = True

        # Act
        result = await emotional_service._calculate_mood_impact(vad_scores, is_admin)

        # Assert
        final_adjustments = result["final_adjustments"]
        assert (
            final_adjustments["valence_delta"] >= -0.05
        )  # Admin protection limits negative impact

    @pytest.mark.asyncio
    async def test_determine_response_style(self, emotional_service):
        """Test response style determination based on emotions."""
        # Test positive response
        vad_scores_positive = {"valence": 0.8, "arousal": 0.6, "dominance": 0.4}
        result_pos = await emotional_service._determine_response_style(
            vad_scores_positive, False
        )
        assert (
            "enthusiastic" in result_pos["tone_modifier"]
            or "excited" in result_pos["tone_modifier"]
        )

        # Test negative response
        vad_scores_negative = {"valence": -0.8, "arousal": 0.6, "dominance": -0.2}
        result_neg = await emotional_service._determine_response_style(
            vad_scores_negative, False
        )
        assert (
            "supportive" in result_neg["tone_modifier"]
            or "caring" in result_neg["tone_modifier"]
        )

        # Test calm response
        vad_scores_calm = {"valence": 0.1, "arousal": -0.6, "dominance": 0.1}
        result_calm = await emotional_service._determine_response_style(
            vad_scores_calm, False
        )
        assert (
            "calm" in result_calm["tone_modifier"]
            or "soothing" in result_calm["tone_modifier"]
        )

    def test_generate_immediate_feedback_memory_created(self, emotional_service):
        """Test immediate feedback generation when memory is created."""
        # Arrange
        memory_decision = {
            "should_memorize": True,
            "simple_content": "John is a software engineer from New York",
        }

        # Act
        feedback = emotional_service._generate_immediate_feedback(memory_decision)

        # Assert
        assert "📝" in feedback
        assert "remember" in feedback.lower()
        assert "software engineer" in feedback

    def test_generate_immediate_feedback_no_memory(self, emotional_service):
        """Test immediate feedback generation when no memory is created."""
        # Arrange
        memory_decision = {"should_memorize": False}

        # Act
        feedback = emotional_service._generate_immediate_feedback(memory_decision)

        # Assert
        assert feedback == "Got it!"

    def test_extract_keywords(self, emotional_service):
        """Test keyword extraction from message."""
        # Test normal message
        message = "The software developer works on artificial intelligence projects"
        keywords = emotional_service._extract_keywords(message)

        # Should extract meaningful keywords
        assert "software" in keywords
        assert "developer" in keywords
        assert "artificial" in keywords
        assert "intelligence" in keywords
        assert "projects" in keywords

        # Should filter out stop words
        assert "the" not in keywords
        assert "on" not in keywords

    @pytest.mark.asyncio
    async def test_extract_vad_emotions_heuristics(self, emotional_service):
        """Test VAD emotion extraction using heuristics."""
        # Test positive message
        positive_message = "I love this amazing work! Thank you so much!"
        result = await emotional_service._extract_vad_emotions_heuristics(
            positive_message, False
        )

        assert result["valence"] > 0.5  # Should detect positive
        assert result["arousal"] > 0.2  # Should detect excitement
        assert isinstance(result["dominance"], float)

        # Test negative message
        negative_message = "This is terrible and frustrating. I hate it!"
        result = await emotional_service._extract_vad_emotions_heuristics(
            negative_message, False
        )

        assert result["valence"] < -0.3  # Should detect negative
        assert result["arousal"] > 0.2  # Should detect arousal from negative emotion

        # Test admin bias
        result_admin = await emotional_service._extract_vad_emotions_heuristics(
            "ok message", True
        )
        result_regular = await emotional_service._extract_vad_emotions_heuristics(
            "ok message", False
        )

        # Admin should get positive bias
        assert result_admin["valence"] > result_regular["valence"]
