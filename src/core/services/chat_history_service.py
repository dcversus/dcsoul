import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Union

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.message import Message
from src.core.models.user import User
from src.core.services.llm_service import LLMService
from src.core.types.shared_types import JSONValue

"""
Chat History Service - Manages persistent chat history and summarization.

Implements multi-room support with automatic summarization every 100 messages.
Each chat maintains its own history and summary chain for context preservation."""


logger = logging.getLogger(__name__)


class ChatHistoryService:
    """Service for managing chat history with automatic summarization."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize ChatHistoryService with database session.

        Args:
            session: Async SQLAlchemy session
        """
        self.session = session
        self.llm_service = LLMService()
        self._summarization_prompt_template = self._load_summarization_prompt()
        self._background_tasks: set[asyncio.Task] = set()

    def _load_summarization_prompt(self) -> str:
        """Load the summarization prompt template."""
        return """Analyze this conversation and create a comprehensive summary.

Previous Summary (if any):
{previous_summary}

Recent Messages (last 100):
{messages}

Instructions:
1. Create a concise summary of the main topics discussed
2. Mention key participants and their roles/relationships
3. Note any important decisions, events, or emotional moments
4. Preserve context that would be valuable for future conversations
5. Include any ongoing topics or unresolved discussions
6. Keep the summary under 500 words
7. Use the same language as the conversation (Russian/Cyrillic or English)

Format your response as a clean summary that can serve as context for future interactions in this chat."""

    async def get_chat_history(
        self,
        chat_id: int,
        limit: int = 50,
        include_summaries: Union[str, list, bool] = True,
    ) -> dict[str, JSONValue]:
        """Get chat history with optional summaries for context.

        Args:
            chat_id: Telegram chat ID
            limit: Maximum number of recent messages to retrieve
            include_summaries: Whether to include chat summaries in context

        Returns:
            Dictionary containing messages, summaries, and metadata
        """
        # Get recent messages
        messages_query = (
            select(Message)
            .where(Message.chat_id == chat_id)
            .order_by(desc(Message.timestamp))
            .limit(limit)
        )
        messages_result = await self.session.execute(messages_query)
        messages = messages_result.scalars().all()

        # Convert to chronological order
        messages = list(reversed(messages))

        # Get chat summaries if requested
        summaries = []
        if include_summaries:
            summaries = await self._get_chat_summaries(chat_id)

        # Get basic chat stats
        stats = await self._get_chat_stats(chat_id)

        return {
            "chat_id": chat_id,
            "messages": [msg.to_typed_dict() for msg in messages],
            "summaries": summaries,
            "stats": stats,
            "total_messages": stats.get("total_messages", 0),
            "last_activity": stats.get("last_activity"),
            "active_participants": stats.get("active_participants", []),
        }

    async def add_message(
        self,
        user_id: int,
        chat_id: int,
        message_id: int,
        text: str,
        message_type: str = "text",
        language: Optional[str] = None,
    ) -> Message:
        """Add a message to chat history and check if summarization is needed.

        Args:
            user_id: Telegram user ID
            chat_id: Telegram chat ID
            message_id: Telegram message ID
            text: Message text content
            message_type: Type of message (text, photo, etc.)
            language: Message language code

        Returns:
            Created Message object
        """
        # Map telegram_id to internal database user_id
        db_user_id = await self._get_or_create_user(user_id)

        # Create and store message
        message = Message(
            user_id=db_user_id,
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            message_type=message_type,
            language=language,
            timestamp=datetime.utcnow(),
        )
        self.session.add(message)
        await self.session.commit()
        await self.session.refresh(message)

        # Check if summarization is needed (every 100 messages)
        message_count = await self._get_chat_message_count(chat_id)
        if message_count % 100 == 0:
            # Schedule background summarization
            task = asyncio.create_task(self._summarize_chat(chat_id))
            # Add reference to prevent task from being garbage collected
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        return message

    async def _get_or_create_user(self, telegram_id: int) -> int:
        """Get or create a user in the database.

        Args:
            telegram_id: Telegram user ID

        Returns:
            Internal database user ID
        """
        # Check if user exists
        stmt = select(User.id).where(User.telegram_id == telegram_id)
        result = await self.session.execute(stmt)
        db_user_id = result.scalar_one_or_none()

        if db_user_id is None:
            # Create new user
            user = User(
                telegram_id=telegram_id,
                is_friend=False,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            self.session.add(user)
            await self.session.flush()  # Get the id without committing
            db_user_id = user.id

        return db_user_id

    async def _get_chat_summaries(
        self, _chat_id: int, _limit: int = 5
    ) -> list[dict[str, JSONValue]]:
        """Get recent summaries for a chat.

        Args:
            chat_id: Telegram chat ID
            limit: Maximum number of summaries to retrieve

        Returns:
            List of chat summaries ordered by creation time
        """
        # This would query from a chat_summaries table when implemented
        # For now, return empty list
        return []

    async def _get_chat_stats(self, chat_id: int) -> dict[str, JSONValue]:
        """Get basic statistics for a chat.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Dictionary with chat statistics
        """
        # Total messages
        total_messages_query = select(func.count(Message.id)).where(
            Message.chat_id == chat_id
        )
        total_messages_result = await self.session.execute(total_messages_query)
        total_messages = total_messages_result.scalar() or 0

        # Last activity
        last_activity_query = (
            select(Message.timestamp)
            .where(Message.chat_id == chat_id)
            .order_by(desc(Message.timestamp))
            .limit(1)
        )
        last_activity_result = await self.session.execute(last_activity_query)
        last_activity = last_activity_result.scalar()

        # Active participants (users who sent messages in last 7 days)
        week_ago = datetime.utcnow() - timedelta(days=7)
        active_participants_query = (
            select(func.distinct(Message.user_id))
            .where(Message.chat_id == chat_id)
            .where(Message.timestamp >= week_ago)
        )
        active_participants_result = await self.session.execute(
            active_participants_query
        )
        active_participants = active_participants_result.scalars().all()

        return {
            "total_messages": total_messages,
            "last_activity": last_activity,
            "active_participants": list(active_participants),
        }

    async def _get_chat_message_count(self, chat_id: int) -> int:
        """Get total message count for a chat.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Total number of messages in the chat
        """
        query = select(func.count(Message.id)).where(Message.chat_id == chat_id)
        result = await self.session.execute(query)
        return result.scalar() or 0

    async def _summarize_chat(self, chat_id: int) -> Optional[str]:
        """Generate a summary for a chat after 100 messages.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Generated summary text or None if summarization failed
        """
        try:
            logger.info(f"Starting summarization for chat {chat_id}")

            # Get last 100 messages
            messages_query = (
                select(Message)
                .where(Message.chat_id == chat_id)
                .order_by(desc(Message.timestamp))
                .limit(100)
            )
            messages_result = await self.session.execute(messages_query)
            messages = messages_result.scalars().all()

            if not messages:
                logger.warning(f"No messages found for chat {chat_id}")
                return None

            # Convert to chronological order
            messages = list(reversed(messages))

            # Get previous summary if exists
            previous_summary = await self._get_latest_summary(chat_id)

            # Format messages for LLM
            formatted_messages = []
            for msg in messages:
                user_info = f"User{msg.user_id}"
                # In a real implementation, you'd fetch user details
                message_text = f"{user_info}: {msg.text or '[media]'}"
                formatted_messages.append(message_text)

            messages_text = "\n".join(formatted_messages)

            # Create prompt
            prompt = self._summarization_prompt_template.format(
                previous_summary=previous_summary or "No previous summary available.",
                messages=messages_text,
            )

            # Generate summary using LLM
            response = await self.llm_service.client.chat.completions.create(
                model="gpt-4o-mini",  # Use cost-effective model
                messages=[{"role": "user", "content": prompt}],
                max_tokens=800,  # Allow for comprehensive summary
                temperature=0.3,  # Lower temperature for consistency
            )

            summary = response.choices[0].message.content.strip()

            # Store the summary
            await self._store_summary(chat_id, summary, messages[0].timestamp)

            logger.info(
                f"Generated summary for chat {chat_id}: {len(summary)} characters"
            )
            return summary

        except Exception as e:
            logger.error(f"Error summarizing chat {chat_id}: {e}")
            return None

    async def _get_latest_summary(self, _chat_id: int) -> Optional[str]:
        """Get the latest summary for a chat.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Latest summary text or None if no summaries exist
        """
        # This would query from a chat_summaries table when implemented
        # For now, return None
        return None

    async def _store_summary(
        self, chat_id: int, summary: str, _last_message_time: datetime
    ) -> None:
        """Store a chat summary.

        Args:
            chat_id: Telegram chat ID
            summary: Generated summary text
            last_message_time: Timestamp of the last message in the summary period
        """
        # This would store in a chat_summaries table when implemented
        # For now, just log the summary
        logger.info(f"Summary for chat {chat_id}: {summary[:100]}...")

    async def get_all_chat_summaries(self) -> dict[int, dict[str, JSONValue]]:
        """Get summaries for all chats (for /status command).

        Returns:
            Dictionary mapping chat_id to summary information
        """
        # This would query all chat summaries when implemented
        # For now, return empty dict
        return {}

    async def cleanup_old_messages(self, days_to_keep: int = 30) -> int:
        """Clean up old messages to manage database size.

        Args:
            days_to_keep: Number of days to keep messages

        Returns:
            Number of messages deleted
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)

        # Count messages to be deleted
        count_query = select(func.count(Message.id)).where(
            Message.timestamp < cutoff_date
        )
        count_result = await self.session.execute(count_query)
        messages_to_delete = count_result.scalar() or 0

        if messages_to_delete > 0:
            logger.info(
                f"Cleaning up {messages_to_delete} old messages older than {cutoff_date}"
            )
            # In a real implementation, you'd delete old messages here
            # For now, just return the count

        return messages_to_delete

    async def get_chat_context_for_llm(
        self, chat_id: int, max_context_messages: int = 20
    ) -> str:
        """Get formatted chat context for LLM consumption.

        Args:
            chat_id: Telegram chat ID
            max_context_messages: Maximum number of messages to include

        Returns:
            Formatted context string for LLM
        """
        # Get recent messages
        messages_query = (
            select(Message)
            .where(Message.chat_id == chat_id)
            .order_by(desc(Message.timestamp))
            .limit(max_context_messages)
        )
        messages_result = await self.session.execute(messages_query)
        messages = messages_result.scalars().all()

        # Convert to chronological order
        messages = list(reversed(messages))

        # Get latest summary
        latest_summary = await self._get_latest_summary(chat_id)

        # Format context
        context_parts = []

        if latest_summary:
            context_parts.append(f"Chat Summary: {latest_summary}")
            context_parts.append("")  # Empty line

        context_parts.append("Recent Messages:")
        for msg in messages:
            # In a real implementation, you'd fetch user details
            user_info = f"User{msg.user_id}"
            message_text = msg.text or "[media]"
            context_parts.append(f"{user_info}: {message_text}")

        return "\n".join(context_parts)


# Global service instance
chat_history_service: Optional[ChatHistoryService] = None


def get_chat_history_service(session: AsyncSession) -> ChatHistoryService:
    """Get or create the chat history service instance.

    Args:
        session: Async SQLAlchemy session

    Returns:
        ChatHistoryService instance
    """
    global chat_history_service
    if chat_history_service is None:
        chat_history_service = ChatHistoryService(session)
    return chat_history_service
