"""
LLM Error Handler Service

Provides centralized error handling for LLM service operations across handlers.
Includes proper logging, user-friendly error messages, and error recovery strategies."""

import logging
from typing import Optional, Union

from src.core.services.llm_service import (
    LLMServiceError,
    OpenAIAPIError,
    RateLimitError,
    TimeoutError,
    TokenLimitError,
)
from src.core.types.shared_types import JSONValue

logger = logging.getLogger(__name__)


class LLMErrorHandler:
    """Centralized error handler for LLM service operations."""

    @staticmethod
    def get_user_friendly_error(error: Exception) -> str:
        """
        Convert LLM service errors to user-friendly messages.

        Args:
            error: The exception that occurred

        Returns:
            User-friendly error message with kawai personality
        """
        if isinstance(error, RateLimitError):
            return (
                "Myaw~ I'm getting too many requests right now! 😿 "
                "Please try again in a moment!"
            )

        elif isinstance(error, TimeoutError):
            return "Nya~ My brain is taking too long to think! 😅 Please try again!"

        elif isinstance(error, TokenLimitError):
            return (
                "Myaw~ Our conversation got too long for my memory! 💕 "
                "Let's start fresh!"
            )

        elif isinstance(error, OpenAIAPIError):
            return (
                "Oh no~ Something went wrong with my AI brain! 😿 "
                "Please try again later!"
            )

        elif isinstance(error, LLMServiceError):
            return "Myaw~ I'm having some technical difficulties! 💔 Please try again!"

        else:
            return "Something unexpected happened! 😿 Please try again!"

    @staticmethod
    def should_retry(error: Exception) -> Union[str, list, bool]:
        """
        Determine if an error is retryable.

        Args:
            error: The exception that occurred

        Returns:
            True if the operation should be retried
        """
        # These errors are typically retryable
        return isinstance(error, (RateLimitError, TimeoutError, OpenAIAPIError))

    @staticmethod
    def log_error(error: Exception, context: dict[str, JSONValue]) -> None:
        """
        Log error with context information.

        Args:
            error: The exception that occurred
            context: Context information about the error
        """
        error_info = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "context": context,
        }

        if isinstance(error, RateLimitError):
            logger.warning(f"LLM Rate Limit Error: {error_info}")
        elif isinstance(error, (TimeoutError, TokenLimitError)):
            logger.error(f"LLM Service Error: {error_info}")
        elif isinstance(error, OpenAIAPIError):
            logger.error(f"OpenAI API Error: {error_info}")
        else:
            logger.error(f"Unexpected LLM Error: {error_info}", exc_info=True)

    @staticmethod
    async def handle_llm_call(
        operation,
        context: dict[str, JSONValue],
        fallback_response: str = "Myaw~ Something went wrong with my brain! 😿",
    ) -> str:
        """
        Safely execute an LLM operation with error handling.

        Args:
            operation: The async LLM operation to execute
            context: Context information for error logging
            fallback_response: Default response if operation fails

        Returns:
            LLM response or user-friendly error message
        """
        try:
            result = await operation()

            # Handle different return types
            if hasattr(result, "content") and result.content:
                return result.content
            elif isinstance(result, str):
                return result
            else:
                logger.warning(f"Unexpected LLM response type: {type(result)}")
                return str(result) if result else fallback_response

        except (
            RateLimitError,
            TimeoutError,
            TokenLimitError,
            OpenAIAPIError,
            LLMServiceError,
        ) as e:
            LLMErrorHandler.log_error(e, context)
            return LLMErrorHandler.get_user_friendly_error(e)

        except Exception:
            error_context = {**context, "unexpected_error": True}
            logger.error(
                f"Unexpected error in LLM operation: {error_context}", exc_info=True
            )
            return fallback_response

    @staticmethod
    def get_error_recovery_suggestion(error: Exception) -> Optional[str]:
        """
        Get suggestion for recovering from the error.

        Args:
            error: The exception that occurred

        Returns:
            Recovery suggestion or None
        """
        if isinstance(error, RateLimitError):
            return "Please wait a moment before trying again."

        elif isinstance(error, TimeoutError):
            return "Try asking a shorter question or try again."

        elif isinstance(error, TokenLimitError):
            return "Our conversation got too long. You can start a new conversation!"

        elif isinstance(error, OpenAIAPIError):
            return "Please try again in a few minutes."

        return None

    @staticmethod
    def create_error_response(
        error: Exception,
        include_suggestion: Union[str, list, bool] = True,
        context: Optional[dict] = None,
    ) -> dict[str, JSONValue]:
        """
        Create a structured error response.

        Args:
            error: The exception that occurred
            include_suggestion: Whether to include recovery suggestion
            context: Error context information

        Returns:
            Structured error response
        """
        user_message = LLMErrorHandler.get_user_friendly_error(error)
        response = {
            "success": False,
            "error_type": type(error).__name__,
            "user_message": user_message,
            "retryable": LLMErrorHandler.should_retry(error),
        }

        if include_suggestion:
            suggestion = LLMErrorHandler.get_error_recovery_suggestion(error)
            if suggestion:
                response["suggestion"] = suggestion

        if context:
            response["context"] = context

        return response


class SafeLLMCaller:
    """Wrapper class for safe LLM operations with error handling."""

    def __init__(self, default_context: Optional[dict] = None) -> None:
        """
        Initialize safe LLM caller.

        Args:
            default_context: Default context information for error logging
        """
        self.default_context = default_context or {}

    async def safe_get_response(
        self,
        llm_service,
        user_message: str,
        user_info: dict[str, JSONValue],
        chat_info: dict[str, JSONValue],
        **kwargs,
    ) -> str:
        """
        Safely call LLM service get_response with error handling.

        Args:
            llm_service: The LLM service instance
            user_message: User's message
            user_info: User information
            chat_info: Chat information
            **kwargs: Additional parameters for get_response

        Returns:
            LLM response or user-friendly error message
        """
        context = {
            **self.default_context,
            "operation": "get_response",
            "user_message": user_message[:100],  # Truncate for privacy
            "user_id": user_info.get("telegram_id"),
            "chat_id": chat_info.get("chat_id"),
        }

        async def operation():
            return await llm_service.get_response(
                user_message=user_message,
                user_info=user_info,
                chat_info=chat_info,
                **kwargs,
            )

        return await LLMErrorHandler.handle_llm_call(operation, context)

    async def safe_get_response_after_tools(
        self,
        llm_service,
        user_message: str,
        user_info: dict[str, JSONValue],
        chat_info: dict[str, JSONValue],
        tool_calls,
        tool_results,
        **kwargs,
    ) -> str:
        """
        Safely call LLM service get_response_after_tools with error handling.

        Args:
            llm_service: The LLM service instance
            user_message: Original user message
            user_info: User information
            chat_info: Chat information
            tool_calls: Tool calls made by LLM
            tool_results: Tool execution results
            **kwargs: Additional parameters

        Returns:
            LLM response or user-friendly error message
        """
        context = {
            **self.default_context,
            "operation": "get_response_after_tools",
            "user_message": user_message[:100],
            "user_id": user_info.get("telegram_id"),
            "chat_id": chat_info.get("chat_id"),
            "tool_count": len(tool_calls) if tool_calls else 0,
        }

        async def operation():
            return await llm_service.get_response_after_tools(
                user_message=user_message,
                user_info=user_info,
                chat_info=chat_info,
                tool_calls=tool_calls,
                tool_results=tool_results,
                **kwargs,
            )

        return await LLMErrorHandler.handle_llm_call(operation, context)

    async def safe_get_function_call_response(
        self,
        llm_service,
        user_message: str,
        user_info: dict[str, JSONValue],
        chat_info: dict[str, JSONValue],
        tools,
        **kwargs,
    ) -> tuple[Optional[str], Optional[dict]]:
        """
        Safely call LLM service get_function_call_response with error handling.

        Args:
            llm_service: The LLM service instance
            user_message: User's message
            user_info: User information
            chat_info: Chat information
            tools: Available tools
            **kwargs: Additional parameters

        Returns:
            Tuple of (text_response, function_call) or error message
        """
        context = {
            **self.default_context,
            "operation": "get_function_call_response",
            "user_message": user_message[:100],
            "user_id": user_info.get("telegram_id"),
            "chat_id": chat_info.get("chat_id"),
            "tool_count": len(tools) if tools else 0,
        }

        try:
            return await llm_service.get_function_call_response(
                user_message=user_message,
                user_info=user_info,
                chat_info=chat_info,
                tools=tools,
                **kwargs,
            )
        except (
            RateLimitError,
            TimeoutError,
            TokenLimitError,
            OpenAIAPIError,
            LLMServiceError,
        ) as e:
            LLMErrorHandler.log_error(e, context)
            user_message = LLMErrorHandler.get_user_friendly_error(e)
            return (user_message, None)
        except Exception:
            error_context = {**context, "unexpected_error": True}
            logger.error(
                f"Unexpected error in function call response: {error_context}",
                exc_info=True,
            )
            return ("Myaw~ Something went wrong with my brain! 😿", None)


# Global safe caller instance
safe_llm_caller = SafeLLMCaller()
