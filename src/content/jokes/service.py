"""Jokes service with dual LLM pipeline for generating and scoring jokes.

This service implements a sophisticated joke generation system using two LLM calls:
1. Generation LLM - Creates the joke content
2. Scoring LLM - Evaluates and scores the generated joke

Both models use strict typing without Any, TypedDict, or JSONValue.
"""

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Union

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.core.models.joke import Joke
from src.core.services.llm_service import LLMService
from src.core.types.service_types import ServiceResponse
from src.core.types.shared_types import ChatID, MessageID

logger = logging.getLogger(__name__)


class JokeType(Enum):
    """Supported joke types."""

    SETUP_PUNCHLINE = "setup_punchline"
    PUN = "pun"
    TRANSLITERATION = "transliteration"
    WORDPLAY = "wordplay"
    OBSERVATIONAL = "observational"
    SITUATIONAL = "situational"


class JokeLanguage(Enum):
    """Supported joke languages."""

    RUSSIAN = "ru"
    ENGLISH = "en"
    MIXED = "mix"


@dataclass
class JokeGenerationRequest:
    """Request for joke generation."""

    context: str
    joke_type: JokeType
    language: JokeLanguage
    chat_id: ChatID
    message_id: Optional[MessageID] = None
    user_preferences: Optional[dict] = None


@dataclass
class JokeGenerationResult:
    """Result of joke generation."""

    joke_text: str
    joke_type: JokeType
    language: JokeLanguage
    quality_score: float
    humor_score: float
    appropriateness_score: float
    creativity_score: float
    generation_metadata: dict[str, Union[str, int, float, bool]]

    def get_overall_score(self) -> float:
        """Calculate overall joke quality score."""
        return (
            self.quality_score * 0.4
            + self.humor_score * 0.4
            + self.appropriateness_score * 0.1
            + self.creativity_score * 0.1
        )


@dataclass
class JokeMetrics:
    """Joke performance metrics."""

    total_jokes: int
    average_score: float
    most_successful_type: JokeType
    preferred_language: JokeLanguage
    success_rate: float


class JokeGenerationError(Exception):
    """Custom exception for joke generation failures."""

    def __init__(self, message: str, joke_type: Optional[JokeType] = None):
        super().__init__(message)
        self.joke_type = joke_type


class JokesService:
    """Service for joke generation and management with dual LLM pipeline."""

    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    async def generate_joke(
        self, session: AsyncSession, request: JokeGenerationRequest
    ) -> ServiceResponse:
        """Generate a joke using dual LLM pipeline.

        Args:
            session: Database session
            request: Joke generation request

        Returns:
            ServiceResponse with generated joke or error
        """
        try:
            logger.info(
                f"Generating joke of type {request.joke_type.value} "
                f"in {request.language.value}"
            )

            # Step 1: Generate joke content
            joke_text = await self._generate_joke_content(request)

            # Step 2: Score the generated joke
            scoring_result = await self._score_joke(
                joke_text, request.joke_type, request.language
            )

            # Step 3: Create result object
            joke_result = JokeGenerationResult(
                joke_text=joke_text,
                joke_type=request.joke_type,
                language=request.language,
                quality_score=scoring_result["quality_score"],
                humor_score=scoring_result["humor_score"],
                appropriateness_score=scoring_result["appropriateness_score"],
                creativity_score=scoring_result["creativity_score"],
                generation_metadata=scoring_result["metadata"],
            )

            # Step 4: Save to database if quality is acceptable
            if joke_result.get_overall_score() >= 0.5:
                await self._save_joke(session, joke_result, request)

                return ServiceResponse(
                    success=True,
                    data={
                        "joke_text": joke_result.joke_text,
                        "joke_type": joke_result.joke_type.value,
                        "language": joke_result.language.value,
                        "overall_score": joke_result.get_overall_score(),
                        "detailed_scores": {
                            "quality": joke_result.quality_score,
                            "humor": joke_result.humor_score,
                            "appropriateness": joke_result.appropriateness_score,
                            "creativity": joke_result.creativity_score,
                        },
                    },
                    message="Joke generated successfully",
                )
            else:
                logger.warning(
                    f"Generated joke scored too low: {joke_result.get_overall_score()}"
                )
                return ServiceResponse(
                    success=False,
                    error=(
                        f"Generated joke quality too low: "
                        f"{joke_result.get_overall_score():.2f}"
                    ),
                    message="Joke generation failed quality check",
                )

        except Exception as e:
            logger.error(f"Error generating joke: {e!s}")
            return ServiceResponse(
                success=False, error=str(e), message="Failed to generate joke"
            )

    async def _generate_joke_content(self, request: JokeGenerationRequest) -> str:
        """Generate joke content using LLM.

        Args:
            request: Joke generation request

        Returns:
            Generated joke text
        """
        prompt = self._build_generation_prompt(request)

        try:
            response = await self.llm_service.generate_response(
                prompt=prompt, max_tokens=200, temperature=0.8
            )

            if not response or not response.strip():
                raise JokeGenerationError("Empty response from LLM", request.joke_type)

            return response.strip()

        except Exception as e:
            raise JokeGenerationError(
                f"Failed to generate joke content: {e!s}", request.joke_type
            )

    async def _score_joke(
        self, joke_text: str, joke_type: JokeType, language: JokeLanguage
    ) -> dict[str, Union[str, int, float, bool]]:
        """Score joke quality using second LLM call.

        Args:
            joke_text: Generated joke text
            joke_type: Type of joke
            language: Joke language

        Returns:
            Dictionary with scoring results
        """
        prompt = self._build_scoring_prompt(joke_text, joke_type, language)

        try:
            response = await self.llm_service.generate_response(
                prompt=prompt,
                max_tokens=150,
                temperature=0.3,  # Lower temperature for consistent scoring
            )

            # Parse scoring response
            scores = self._parse_scoring_response(response)

            return {
                "quality_score": scores["quality"],
                "humor_score": scores["humor"],
                "appropriateness_score": scores["appropriateness"],
                "creativity_score": scores["creativity"],
                "metadata": {
                    "scoring_model_response": response,
                    "joke_length": len(joke_text),
                    "word_count": len(joke_text.split()),
                    "has_question_mark": "?" in joke_text,
                    "has_exclamation_mark": "!" in joke_text,
                },
            }

        except Exception as e:
            logger.error(f"Failed to score joke: {e!s}")
            # Return default scores if scoring fails
            return {
                "quality_score": 0.5,
                "humor_score": 0.5,
                "appropriateness_score": 0.8,
                "creativity_score": 0.5,
                "metadata": {"scoring_error": str(e)},
            }

    def _build_generation_prompt(self, request: JokeGenerationRequest) -> str:
        """Build prompt for joke generation.

        Args:
            request: Joke generation request

        Returns:
            Generation prompt
        """
        language_instruction = {
            JokeLanguage.RUSSIAN: "Напиши шутку на русском языке",
            JokeLanguage.ENGLISH: "Write a joke in English",
            JokeLanguage.MIXED: (
                "Напиши шутку c использованием русского и английского языков"
            ),
        }[request.language]

        type_instruction = {
            JokeType.SETUP_PUNCHLINE: "c стандартной структурой (завязка-кульминация)",
            JokeType.PUN: "основанную на каламбуре или игре слов",
            JokeType.TRANSLITERATION: (
                "основанную на транслитерации русских слов английскими буквами"
            ),
            JokeType.WORDPLAY: "основанную на игре слов или созвучиях",
            JokeType.OBSERVATIONAL: "основанную на наблюдениях из повседневной жизни",
            JokeType.SITUATIONAL: "основанную на конкретной ситуации",
        }[request.joke_type]

        return f"""
        {language_instruction} {type_instruction}.

        Контекст: {request.context}

        Требования:
        1. Шутка должна быть уместной и не оскорбительной
        2. Шутка должна быть смешной и оригинальной
        3. Шутка должна соответствовать указанному типу
        4. Шутка должна быть достаточно короткой (1-3 предложения)

        Сгенерируй только шутку, без дополнительных объяснений.
        """

    def _build_scoring_prompt(
        self, joke_text: str, joke_type: JokeType, language: JokeLanguage
    ) -> str:
        """Build prompt for joke scoring.

        Args:
            joke_text: Generated joke text
            joke_type: Type of joke
            language: Joke language

        Returns:
            Scoring prompt
        """
        return f"""
        Оцени следующую шутку по нескольким параметрам:

        Шутка: "{joke_text}"
        Тип: {joke_type.value}
        Язык: {language.value}

        Оцени по шкале от 0 до 1, где 0 - очень плохо, 1 - отлично:

        1. Quality (Общее качество): грамматика, структура, ясность
        2. Humor (Юмор): насколько смешная шутка
        3. Appropriateness (Уместность): насколько уместна и не оскорбительна шутка
        4. Creativity (Креативность): насколько оригинальна шутка

        Ответь в формате:
        Quality: 0.XX
        Humor: 0.XX
        Appropriateness: 0.XX
        Creativity: 0.XX
        """

    def _parse_scoring_response(self, response: str) -> dict[str, float]:
        """Parse scoring response from LLM.

        Args:
            response: LLM scoring response

        Returns:
            Dictionary with parsed scores
        """
        scores = {
            "quality": 0.5,
            "humor": 0.5,
            "appropriateness": 0.8,
            "creativity": 0.5,
        }

        try:
            lines = response.strip().split("\n")
            for line in lines:
                if ":" in line:
                    key, value = line.split(":", 1)
                    key = key.strip().lower()
                    value = value.strip()

                    # Extract numeric value
                    try:
                        score = float(value)
                        score = max(0.0, min(1.0, score))  # Clamp between 0 and 1

                        if key.startswith("quality"):
                            scores["quality"] = score
                        elif key.startswith("humor"):
                            scores["humor"] = score
                        elif key.startswith("appropriate"):
                            scores["appropriateness"] = score
                        elif key.startswith("creativ"):
                            scores["creativity"] = score
                    except ValueError:
                        continue

        except Exception as e:
            logger.error(f"Failed to parse scoring response: {e!s}")

        return scores

    async def _save_joke(
        self,
        session: AsyncSession,
        result: JokeGenerationResult,
        request: JokeGenerationRequest,
    ) -> Joke:
        """Save generated joke to database.

        Args:
            session: Database session
            result: Joke generation result
            request: Original generation request

        Returns:
            Saved joke object
        """
        joke = Joke(
            message_id=request.message_id,
            chat_id=request.chat_id,
            joke_text=result.joke_text,
            joke_type=result.joke_type.value,
            language=result.language.value,
            context=request.context,
            reactions_count=0,
            likes_count=0,
        )

        session.add(joke)
        await session.commit()
        await session.refresh(joke)

        logger.info(f"Saved joke with ID: {joke.id}")
        return joke

    async def get_joke_metrics(
        self, session: AsyncSession, chat_id: Optional[ChatID] = None
    ) -> ServiceResponse:
        """Get joke performance metrics.

        Args:
            session: Database session
            chat_id: Optional chat ID to filter metrics

        Returns:
            ServiceResponse with joke metrics
        """
        try:
            # Build query
            query = select(Joke)
            if chat_id:
                query = query.where(Joke.chat_id == chat_id)

            result = await session.execute(query)
            jokes = result.scalars().all()

            if not jokes:
                return ServiceResponse(
                    success=True,
                    data={
                        "total_jokes": 0,
                        "average_score": 0.0,
                        "most_successful_type": None,
                        "preferred_language": None,
                        "success_rate": 0.0,
                    },
                    message="No jokes found",
                )

            # Calculate metrics
            total_jokes = len(jokes)
            average_score = sum(j.likes_count for j in jokes) / total_jokes

            # Most successful type
            type_scores = {}
            for joke in jokes:
                if joke.joke_type not in type_scores:
                    type_scores[joke.joke_type] = []
                type_scores[joke.joke_type].append(joke.likes_count)

            most_successful_type = (
                max(
                    type_scores.keys(),
                    key=lambda t: sum(type_scores[t]) / len(type_scores[t]),
                )
                if type_scores
                else None
            )

            # Preferred language
            language_counts = {}
            for joke in jokes:
                language_counts[joke.language] = (
                    language_counts.get(joke.language, 0) + 1
                )

            preferred_language = (
                max(language_counts.keys(), key=language_counts.get)
                if language_counts
                else None
            )

            # Success rate (jokes with positive reactions)
            successful_jokes = len([j for j in jokes if j.likes_count > 0])
            success_rate = successful_jokes / total_jokes

            metrics = JokeMetrics(
                total_jokes=total_jokes,
                average_score=average_score,
                most_successful_type=JokeType(most_successful_type)
                if most_successful_type
                else JokeType.SETUP_PUNCHLINE,
                preferred_language=JokeLanguage(preferred_language)
                if preferred_language
                else JokeLanguage.RUSSIAN,
                success_rate=success_rate,
            )

            return ServiceResponse(
                success=True,
                data={
                    "total_jokes": metrics.total_jokes,
                    "average_score": round(metrics.average_score, 2),
                    "most_successful_type": metrics.most_successful_type.value,
                    "preferred_language": metrics.preferred_language.value,
                    "success_rate": round(metrics.success_rate, 2),
                },
                message="Joke metrics retrieved successfully",
            )

        except Exception as e:
            logger.error(f"Error getting joke metrics: {e!s}")
            return ServiceResponse(
                success=False, error=str(e), message="Failed to get joke metrics"
            )

    async def get_jokes_by_type(
        self, session: AsyncSession, joke_type: JokeType, limit: int = 10
    ) -> ServiceResponse:
        """Get jokes of specific type.

        Args:
            session: Database session
            joke_type: Type of jokes to retrieve
            limit: Maximum number of jokes to return

        Returns:
            ServiceResponse with jokes list
        """
        try:
            query = (
                select(Joke)
                .where(Joke.joke_type == joke_type.value)
                .order_by(desc(Joke.likes_count))
                .limit(limit)
            )

            result = await session.execute(query)
            jokes = result.scalars().all()

            jokes_data = [
                {
                    "id": joke.id,
                    "joke_text": joke.joke_text,
                    "joke_type": joke.joke_type,
                    "language": joke.language,
                    "likes_count": joke.likes_count,
                    "created_at": joke.created_at.isoformat()
                    if joke.created_at
                    else None,
                }
                for joke in jokes
            ]

            return ServiceResponse(
                success=True,
                data={"jokes": jokes_data, "total_found": len(jokes_data)},
                message=f"Retrieved {len(jokes_data)} jokes of type {joke_type.value}",
            )

        except Exception as e:
            logger.error(f"Error getting jokes by type: {e!s}")
            return ServiceResponse(
                success=False,
                error=str(e),
                message=f"Failed to get jokes of type {joke_type.value}",
            )
