"""Advanced joke generation tool with two-stage LLM process.

This tool implements PRP-007's advanced joke generation system:
1. Generate 10 jokes using LLM with specific prompts
2. Analyze and choose the best option with reasoning and scoring
3. Return best joke with evaluation results
4. Can regenerate if score is too low

Features:
- Two-stage LLM process (generation + evaluation)
- Configurable joke categories (dad, programming, general)
- Quality scoring and reasoning
- Family-friendly content filtering
- Regeneration if quality threshold not met"""

import json
import logging
from pathlib import Path
from typing import TypedDict, Union

# Import required services and models
try:
    from src.core.models.joke import Joke
    from src.core.services.llm_service import LLMService
except ImportError:
    # Define fallback types if imports fail
    class Joke:
        pass

    class LLMService:
        pass


# Forward declarations for types that will be defined or imported later
class JokeData(TypedDict):
    """TypedDict for joke data."""

    joke: str
    category: str


class JokeScore(TypedDict):
    """TypedDict for individual joke scoring."""

    joke: str
    humor: float
    originality: float
    family_friendly: float
    cleverness: float
    overall: float


class JokeEvaluation(TypedDict):
    """TypedDict for joke evaluation results."""

    best_joke: JokeData
    overall_score: float
    reasoning: str
    scores: list[JokeScore]


class JokeGenerationResult(TypedDict):
    """TypedDict for joke generation result."""

    success: Union[str, list, bool]
    joke: Union[Joke, None]
    evaluation: Union[JokeEvaluation, None]
    attempts_used: int
    quality_score: float
    meets_threshold: Union[str, list, bool]
    suggest_retry: Union[str, list, bool]
    error: Union[str, None]


class JokeToolStats(TypedDict):
    """TypedDict for joke tool statistics."""

    quality_threshold: int
    generation_method: str
    features: list[str]


logger = logging.getLogger(__name__)


class JokeTool:
    """
    Consolidated joke generation tool with two-stage LLM process.

    This tool implements comprehensive joke generation with:
    - Context-aware generation using memories/chat history
    - Two-stage LLM process (generation + evaluation)
    - Quality scoring and analysis
    - Family-friendly content filtering
    - Regeneration if quality threshold not met
    """

    def __init__(self, llm_service: LLMService) -> None:
        """
        Initialize Joke Tool.

        Args:
            llm_service: LLM service for joke generation and evaluation
        """
        self.llm_service = llm_service

        # Quality threshold for joke acceptance (0-100)
        self.quality_threshold = 60  # Match requirement: if highest score is below 60

        # Load prompts from files
        self._joke_generation_prompt: str = self._load_prompt("joke.md") or (
            "Generate 10 original, family-friendly jokes. "
            "Mix different joke types: dad jokes, wordplay puns, observational humor, and clever jokes. "
            "Each joke should be clean, wholesome, and suitable for all ages. "
            "Format as JSON array exactly like this: "
            '[{"joke": "joke text", "category": "dad"}, {"joke": "another joke", "category": "general"}]'
        )

        self._joke_evaluation_prompt: str = self._load_prompt("joke_critique.md") or (
            "Evaluate the following jokes and select the best one. Rate each joke on: "
            "1. Humor quality (0-100)\n"
            "2. Originality (0-100)\n"
            "3. Family-friendliness (0-100)\n"
            "4. Cleverness (0-100)\n\n"
            "Provide detailed reasoning for your choice. Format as JSON: "
            '{{"best_joke": {{"joke": "selected joke text", "category": "category"}}, '
            '"overall_score": 85, "reasoning": "Detailed explanation", '
            '"scores": [{{"joke": "joke1", "humor": 80, "originality": 70, "family_friendly": 90, "cleverness": 75, "overall": 78.75}}]}}'
        )

    async def generate_joke(
        self,
        memories_context: Union[str, None] = None,
        chat_context: Union[str, None] = None,
        chat_id: int = 12345,
        min_quality_score: int = 70,
        max_attempts: int = 3,
    ) -> JokeGenerationResult:
        """
        Generate a high-quality joke using two-stage LLM process with context awareness.

        Args:
            memories_context: Memories/personality context for personalization
            chat_context: Recent chat history for context awareness
            chat_id: Chat ID for the joke
            min_quality_score: Minimum quality score (0-100)
            max_attempts: Maximum generation attempts

        Returns:
            JokeGenerationResult with joke, evaluation, and metadata
        """
        best_result: Union[JokeGenerationResult, None] = None
        best_score: float = 0.0

        for attempt in range(max_attempts):
            try:
                logger.info(f"Generating joke (attempt {attempt + 1}/{max_attempts})")

                # Stage 1: Generate 10 jokes using LLM with context and instructions
                jokes = await self._generate_jokes_with_context(
                    memories_context, chat_context
                )
                if not jokes:
                    logger.warning(f"Failed to generate jokes on attempt {attempt + 1}")
                    continue

                # Stage 2: Evaluate and select best joke
                evaluation = await self._evaluate_jokes(jokes)
                if not evaluation:
                    logger.warning(f"Failed to evaluate jokes on attempt {attempt + 1}")
                    continue

                best_joke = evaluation.get("best_joke")
                overall_score: float = float(evaluation.get("overall_score", 0))

                # Validate we have the required data
                if not best_joke or not isinstance(best_joke, dict):
                    logger.warning("Invalid best_joke data in evaluation")
                    continue

                # Type narrowing for best_joke
                if not isinstance(best_joke.get("joke"), str) or not isinstance(
                    best_joke.get("category"), str
                ):
                    logger.warning("Invalid best_joke structure")
                    continue

                # Check if quality threshold met
                if overall_score >= min_quality_score:
                    # Create joke object
                    joke_obj = Joke(
                        chat_id=chat_id,
                        joke_text=best_joke.get("joke", ""),
                        joke_type=best_joke.get("category", "general"),
                        language="en",
                    )

                    result: JokeGenerationResult = {
                        "success": True,
                        "joke": joke_obj,
                        "evaluation": evaluation,
                        "attempts_used": attempt + 1,
                        "quality_score": overall_score,
                        "meets_threshold": True,
                        "suggest_retry": False,
                        "error": None,
                    }

                    logger.info(
                        f"Generated high-quality joke with score {overall_score}"
                    )
                    return result
                else:
                    logger.info(
                        f"Joke score {overall_score} below threshold {min_quality_score}"
                    )

                    # Keep track of best result even if below threshold
                    if overall_score > best_score:
                        best_score = overall_score
                        best_result = {
                            "success": True,
                            "joke": Joke(
                                chat_id=chat_id,
                                joke_text=best_joke.get("joke", ""),
                                joke_type=best_joke.get("category", "general"),
                                language="en",
                            ),
                            "evaluation": evaluation,
                            "attempts_used": attempt + 1,
                            "quality_score": overall_score,
                            "meets_threshold": False,
                            "suggest_retry": True,  # Suggest retry for low scores
                            "error": None,
                        }

            except Exception as e:
                logger.error(f"Error in joke generation attempt {attempt + 1}: {e}")
                continue

        # Return best result even if below threshold
        if best_result:
            logger.warning(f"Returning best joke below threshold: score {best_score}")
            return best_result

        return {
            "success": False,
            "joke": None,
            "evaluation": None,
            "attempts_used": max_attempts,
            "quality_score": 0.0,
            "meets_threshold": False,
            "suggest_retry": False,
            "error": "Failed to generate joke after all attempts",
        }

    async def _generate_jokes_with_context(
        self,
        memories_context: Union[str, None] = None,
        chat_context: Union[str, None] = None,
    ) -> Union[list[JokeData], list[dict[str, str]], dict[str, str], None]:
        """
        Generate a batch of 10 jokes using LLM with context awareness.

        Args:
            memories_context: Memories/personality context for personalization
            chat_context: Recent chat history for context awareness

        Returns:
            List of joke dictionaries or None if failed
        """
        try:
            # Build context-aware prompt
            prompt_parts: list[str] = [self._joke_generation_prompt]

            if memories_context:
                prompt_parts.append(f"\n\n## Context from Memories\n{memories_context}")

            if chat_context:
                prompt_parts.append(f"\n\n## Recent Chat Context\n{chat_context}")

            prompt_parts.append(
                "\n\n## Task\nGenerate 10 original, family-friendly jokes using the guidelines above. "
                "Consider the context provided. Mix different joke types: "
                "dad jokes, wordplay puns, observational humor, and clever jokes. "
                "Each joke should be clean, wholesome, and suitable for all ages.\n\n"
                "Make sure your response is valid JSON that can be parsed."
            )

            full_prompt = "\n".join(prompt_parts)

            response = await self.llm_service.client.chat.completions.create(
                model=self.llm_service.default_model,
                messages=[{"role": "user", "content": full_prompt}],
                temperature=0.8,  # Higher creativity for joke generation
                max_tokens=1500,  # Enough tokens for 10 jokes
            )

            # Extract response text
            choice = response.choices[0]
            response_text = choice.message.content

            if not response_text:
                logger.error("No response from LLM for joke generation")
                return None

            # Parse JSON response
            try:
                jokes_data = json.loads(response_text.strip())
                if isinstance(jokes_data, list):
                    # Type casting: we expect list of dict-like objects with joke and category
                    return [
                        {
                            "joke": str(item.get("joke", "")),
                            "category": str(item.get("category", "general")),
                        }
                        for item in jokes_data
                        if isinstance(item, dict)
                    ]
                else:
                    logger.error(f"Expected list of jokes, got {type(jokes_data)}")
                    return None
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse joke generation JSON: {e}")
                logger.debug(f"Raw response: {response_text}")

                # Try to extract jokes from non-JSON response
                return self._extract_jokes_from_text(response_text)

        except Exception as e:
            logger.error(f"Error generating jokes with context: {e}")
            return None

    async def _evaluate_jokes(
        self, jokes: list[JokeData]
    ) -> Union[JokeEvaluation, None]:
        """
        Evaluate jokes and select the best one using LLM.

        Args:
            jokes: List of joke dictionaries

        Returns:
            JokeEvaluation result with best joke and scores
        """
        try:
            # Format jokes for evaluation
            jokes_text = "\n".join(
                [f"{i + 1}. {joke['joke']}" for i, joke in enumerate(jokes[:10])]
            )

            evaluation_prompt = (
                self._joke_evaluation_prompt
                + f"\n\n## Jokes to Evaluate\n{jokes_text}\n\n"
                "Please evaluate these jokes according to the criteria above and provide the JSON response."
            )

            response = await self.llm_service.client.chat.completions.create(
                model=self.llm_service.default_model,
                messages=[{"role": "user", "content": evaluation_prompt}],
                temperature=0.3,  # Lower temperature for consistent evaluation
                max_tokens=1000,  # Enough tokens for detailed evaluation
            )

            # Extract response text
            choice = response.choices[0]
            response_text = choice.message.content

            if not response_text:
                logger.error("No response from LLM for joke evaluation")
                return None

            # Parse JSON response
            try:
                evaluation_data = json.loads(response_text.strip())

                # Validate required fields and ensure it's a dict
                if not isinstance(evaluation_data, dict) or not all(
                    key in evaluation_data
                    for key in ["best_joke", "overall_score", "reasoning"]
                ):
                    logger.error("Missing required fields in evaluation response")
                    return self._fallback_evaluation(jokes)

                # Type casting for best_joke
                best_joke_raw = evaluation_data.get("best_joke")
                if not isinstance(best_joke_raw, dict):
                    logger.error("Invalid best_joke structure")
                    return self._fallback_evaluation(jokes)

                best_joke = {
                    "joke": str(best_joke_raw.get("joke", "")),
                    "category": str(best_joke_raw.get("category", "general")),
                }

                scores_raw: list = evaluation_data.get("scores", [])
                scores = []
                if isinstance(scores_raw, list):
                    scores.extend(
                        {
                            "joke": str(score_item.get("joke", "")),
                            "humor": float(score_item.get("humor", 0)),
                            "originality": float(score_item.get("originality", 0)),
                            "family_friendly": float(
                                score_item.get("family_friendly", 0)
                            ),
                            "cleverness": float(score_item.get("cleverness", 0)),
                            "overall": float(score_item.get("overall", 0)),
                        }
                        for score_item in scores_raw
                        if isinstance(score_item, dict)
                    )

                evaluation_result: JokeEvaluation = {
                    "best_joke": best_joke,
                    "overall_score": float(evaluation_data.get("overall_score", 0)),
                    "reasoning": str(evaluation_data.get("reasoning", "")),
                    "scores": scores,
                }
                return evaluation_result

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse evaluation JSON: {e}")
                logger.debug(f"Raw response: {response_text}")
                return self._fallback_evaluation(jokes)

        except Exception as e:
            logger.error(f"Error evaluating jokes: {e}")
            return self._fallback_evaluation(jokes)

    def _extract_jokes_from_text(
        self, text: str
    ) -> Union[list[JokeData], list[dict[str, str]], dict[str, str], None]:
        """
        Extract jokes from non-JSON response as fallback.

        Args:
            text: Raw response text

        Returns:
            List of JokeData objects
        """
        jokes: list[JokeData] = []
        lines = text.strip().split("\n")

        for line in lines:
            line = line.strip()
            if line and len(line) > 10:  # Skip short/empty lines
                jokes.append({"joke": line, "category": "general"})
                if len(jokes) >= 10:
                    break

        return jokes if jokes else None

    def _fallback_evaluation(
        self, jokes: list[JokeData]
    ) -> Union[JokeEvaluation, None]:
        """
        Fallback evaluation when LLM evaluation fails.

        Args:
            jokes: List of joke dictionaries

        Returns:
            JokeEvaluation with first joke as best
        """
        if not jokes:
            return None

        # Select first joke as fallback
        best_joke = jokes[0]

        return {
            "best_joke": best_joke,
            "overall_score": 60,  # Default moderate score
            "reasoning": "Fallback evaluation due to LLM evaluation failure. Selected first joke.",
            "scores": [
                {
                    "joke": joke["joke"],
                    "humor": 60,
                    "originality": 60,
                    "family_friendly": 90,
                    "cleverness": 60,
                    "overall": 67.5,
                }
                for joke in jokes[:5]
            ],
        }

    def _load_prompt(self, prompt_file: str) -> Union[str, None]:
        """
        Load prompt from file.

        Args:
            prompt_file: Name of the prompt file to load

        Returns:
            Prompt content as string or None if file not found
        """
        try:
            prompt_path = Path(__file__).parent.parent.parent / "prompts" / prompt_file
            if prompt_path.exists():
                with prompt_path.open(encoding="utf-8") as f:
                    return f.read()
            else:
                logger.warning(f"Prompt file not found: {prompt_path}")
                return None
        except Exception as e:
            logger.error(f"Error loading prompt file {prompt_file}: {e}")
            return None

    def get_tool_stats(self) -> JokeToolStats:
        """
        Get tool statistics and configuration.

        Returns:
            JokeToolStats with tool configuration
        """
        return {
            "quality_threshold": self.quality_threshold,
            "generation_method": "two_stage_llm_context_aware",
            "features": [
                "context_aware_generation",
                "batch_generation",
                "quality_evaluation",
                "family_friendly_filtering",
                "regeneration_on_low_score",
            ],
        }
