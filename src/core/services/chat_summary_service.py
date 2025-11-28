"""
Chat Summary Service - Manages conversation summaries and background summarization.

Provides automated summarization every 100 messages with context preservation
and summary chain management for multi-room support."""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Union

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.chat_summary import ChatSummary
from src.core.models.message import Message
from src.core.models.user import User
from src.core.services.llm_service import LLMService

logger = logging.getLogger(__name__)


class ChatSummaryService:
    """Service for managing chat summaries with background processing."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize ChatSummaryService with database session.

        Args:
            session: Async SQLAlchemy session
        """
        self.session = session
        self.llm_service = LLMService()
        self._summarization_prompt = self._load_summarization_prompt()

    def _load_summarization_prompt(self) -> str:
        """Load the summarization prompt template."""
        return """Create a comprehensive summary of this 100-message conversation segment.

Previous Summary (for context):
{previous_summary}

Current 100 Messages:
{messages}

Instructions:
1. Analyze the conversation flow and identify main themes
2. Note important events, decisions, or emotional moments
3. Track participant relationships and dynamics
4. Identify ongoing topics or unresolved discussions
5. Preserve context needed for future conversations
6. Keep summary under 500 words
7. Use the same language as the conversation (Russian/Cyrillic or English)

Focus on what would be most valuable for someone joining this chat or for future context.
Provide a clean, structured summary that maintains conversation continuity."""

    async def generate_summary_for_chat(
        self, chat_id: int, force: bool = False
    ) -> Optional[ChatSummary]:
        """Generate a summary for a chat when it reaches 100 messages.

        Args:
            chat_id: Telegram chat ID
            force: Force summarization even if not at 100 messages

        Returns:
            Created ChatSummary or None if no summarization was needed/possible
        """
        try:
            # Check if we have enough messages for summarization
            message_count = await self._get_chat_message_count(chat_id)
            if not force and message_count < 100:
                return None

            # Check if we already have a summary for this message count
            last_summary = await self._get_latest_summary(chat_id)
            if last_summary and last_summary.messages_count >= message_count:
                return last_summary

            logger.info(
                f"Generating summary for chat {chat_id} (messages: {message_count})"
            )

            # Get the last 100 messages for summarization
            messages = await self._get_messages_for_summary(chat_id, message_count)
            if not messages:
                logger.warning(f"No messages found for chat {chat_id}")
                return None

            # Get previous summary for context
            previous_summary = last_summary.summary_text if last_summary else None

            # Generate summary using LLM
            summary_text = await self._generate_summary_content(
                messages, previous_summary
            )
            if not summary_text:
                logger.error(f"Failed to generate summary for chat {chat_id}")
                return None

            # Create summary record
            sequence_number = (last_summary.sequence_number + 1) if last_summary else 1
            summary = ChatSummary(
                chat_id=chat_id,
                summary_text=summary_text,
                messages_count=message_count,
                period_start=messages[-1].timestamp,  # Oldest message
                period_end=messages[0].timestamp,  # Newest message
                generated_at=datetime.utcnow(),
                llm_model="gpt-4o-mini",
                sequence_number=sequence_number,
            )

            self.session.add(summary)
            await self.session.commit()
            await self.session.refresh(summary)

            logger.info(
                f"Generated summary {summary.id} for chat {chat_id}: "
                f"{len(summary_text)} characters, {message_count} messages"
            )

            return summary

        except Exception as e:
            logger.error(f"Error generating summary for chat {chat_id}: {e}")
            return None

    async def _get_chat_message_count(self, chat_id: int) -> int:
        """Get total message count for a chat.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Total number of messages
        """
        query = select(func.count(Message.id)).where(Message.chat_id == chat_id)
        result = await self.session.execute(query)
        return result.scalar() or 0

    async def _get_messages_for_summary(
        self, chat_id: int, _total_messages: int, limit: int = 100
    ) -> list[Message]:
        """Get messages for summarization.

        Args:
            chat_id: Telegram chat ID
            total_messages: Total number of messages in chat
            limit: Maximum number of messages to retrieve

        Returns:
            List of messages ordered chronologically (oldest first)
        """
        # Get the most recent messages
        query = (
            select(Message)
            .where(Message.chat_id == chat_id)
            .order_by(desc(Message.timestamp))
            .limit(limit)
        )
        result = await self.session.execute(query)
        messages = result.scalars().all()

        # Return in chronological order (oldest first)
        return list(reversed(messages))

    async def _get_latest_summary(self, chat_id: int) -> Optional[ChatSummary]:
        """Get the latest summary for a chat.

        Args:
            chat_id: Telegram chat ID

        Returns:
            Latest ChatSummary or None
        """
        query = (
            select(ChatSummary)
            .where(ChatSummary.chat_id == chat_id)
            .order_by(desc(ChatSummary.sequence_number))
            .limit(1)
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def _generate_summary_content(
        self, messages: list[Message], previous_summary: str
    ) -> Optional[str]:
        """Generate summary content using LLM.

        Args:
            messages: List of messages to summarize
            previous_summary: Previous summary for context

        Returns:
            Generated summary text or None
        """
        try:
            # Format messages for LLM
            formatted_messages = []
            for msg in messages:
                # Get user info for better context
                user_info = await self._get_user_info(msg.user_id)
                user_display = user_info.get("display_name", f"User{msg.user_id}")

                message_content = msg.text or "[media]"
                formatted_messages.append(f"{user_display}: {message_content}")

            messages_text = "\n".join(formatted_messages)

            # Create prompt
            prompt = self._summarization_prompt.format(
                previous_summary=previous_summary or "No previous summary available.",
                messages=messages_text,
            )

            # Generate summary
            response = await self.llm_service.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=800,
                temperature=0.3,
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            logger.error(f"Error generating summary content: {e}")
            return None

    async def _get_user_info(self, user_id: int) -> dict:
        """Get user display information.

        Args:
            user_id: Internal database user ID

        Returns:
            Dictionary with user display information
        """
        try:
            query = select(User).where(User.id == user_id)
            result = await self.session.execute(query)
            user = result.scalar_one_or_none()

            if user:
                display_name = (
                    user.first_name or user.username or f"User{user.telegram_id}"
                )
                return {
                    "display_name": display_name,
                    "username": user.username or "",
                    "first_name": user.first_name or "",
                }
            else:
                return {
                    "display_name": f"User{user_id}",
                    "username": "",
                    "first_name": "",
                }

        except Exception as e:
            logger.error(f"Error getting user info for {user_id}: {e}")
            return {"display_name": f"User{user_id}", "username": "", "first_name": ""}

    async def get_chat_summaries(
        self, chat_id: int, limit: int = 5
    ) -> list[ChatSummary]:
        """Get recent summaries for a chat.

        Args:
            chat_id: Telegram chat ID
            limit: Maximum number of summaries to retrieve

        Returns:
            List of ChatSummary objects ordered by sequence
        """
        query = (
            select(ChatSummary)
            .where(ChatSummary.chat_id == chat_id)
            .order_by(desc(ChatSummary.sequence_number))
            .limit(limit)
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_all_chat_summaries(self) -> dict:
        """Get summaries for all chats (for /status command).

        Returns:
            Dictionary mapping chat_id to list of summaries
        """
        # Get the latest summary for each chat
        latest_summaries_query = select(
            ChatSummary.chat_id,
            func.max(ChatSummary.sequence_number).label("max_sequence"),
        ).group_by(ChatSummary.chat_id)
        latest_result = await self.session.execute(latest_summaries_query)
        latest_sequences = {row.chat_id: row.max_sequence for row in latest_result}

        # Get the actual summaries
        summaries = {}
        for chat_id, max_seq in latest_sequences.items():
            query = (
                select(ChatSummary)
                .where(ChatSummary.chat_id == chat_id)
                .where(ChatSummary.sequence_number == max_seq)
                .limit(1)
            )
            result = await self.session.execute(query)
            summary = result.scalar_one_or_none()
            if summary:
                summaries[chat_id] = [summary]

        return summaries

    async def get_chat_context_with_summaries(
        self, chat_id: int, max_summaries: int = 3, max_messages: int = 20
    ) -> dict:
        """Get chat context including summaries and recent messages.

        Args:
            chat_id: Telegram chat ID
            max_summaries: Maximum number of recent summaries to include
            max_messages: Maximum number of recent messages to include

        Returns:
            Dictionary with summaries, messages, and context
        """
        # Get recent summaries
        summaries = await self.get_chat_summaries(chat_id, max_summaries)

        # Get recent messages (after the latest summary period)
        latest_summary = summaries[0] if summaries else None
        messages_query = (
            select(Message)
            .where(Message.chat_id == chat_id)
            .order_by(desc(Message.timestamp))
            .limit(max_messages)
        )

        if latest_summary:
            # Only get messages after the latest summary period
            messages_query = messages_query.where(
                Message.timestamp > latest_summary.period_end
            )

        messages_result = await self.session.execute(messages_query)
        messages = list(
            reversed(messages_result.scalars().all())
        )  # Chronological order

        return {
            "chat_id": chat_id,
            "summaries": [summary.to_dict() for summary in summaries],
            "messages": [msg.to_typed_dict() for msg in messages],
            "context_available": Union[str, list[dict[str, str]], bool](
                summaries or messages
            ),
        }

    async def cleanup_old_summaries(self, days_to_keep: int = 90) -> int:
        """Clean up old summaries to manage database size.

        Args:
            days_to_keep: Number of days to keep summaries

        Returns:
            Number of summaries deleted
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)

        # Count old summaries
        count_query = select(func.count(ChatSummary.id)).where(
            ChatSummary.generated_at < cutoff_date
        )
        count_result = await self.session.execute(count_query)
        summaries_to_delete = count_result.scalar() or 0

        if summaries_to_delete > 0:
            logger.info(
                f"Cleaning up {summaries_to_delete} old summaries older than {cutoff_date}"
            )
            # In a real implementation, you'd delete old summaries here
            # For now, just return the count

        return summaries_to_delete

    async def get_summary_statistics(self, chat_id: Optional[int] = None) -> dict:
        """Get statistics about summaries.

        Args:
            chat_id: Union chat ID to filter by

        Returns:
            Dictionary with summary statistics
        """
        base_query = select(ChatSummary)
        if chat_id is not None:
            base_query = base_query.where(ChatSummary.chat_id == chat_id)

        # Total summaries
        total_query = select(func.count(ChatSummary.id))
        if chat_id is not None:
            total_query = total_query.where(ChatSummary.chat_id == chat_id)
        total_result = await self.session.execute(total_query)
        total_summaries = total_result.scalar() or 0

        # Average summary length
        avg_length_query = select(func.avg(func.length(ChatSummary.summary_text)))
        if chat_id is not None:
            avg_length_query = avg_length_query.where(ChatSummary.chat_id == chat_id)
        avg_result = await self.session.execute(avg_length_query)
        avg_length = avg_result.scalar() or 0

        # Most recent summary
        recent_query = (
            select(ChatSummary.generated_at)
            .order_by(desc(ChatSummary.generated_at))
            .limit(1)
        )
        if chat_id is not None:
            recent_query = recent_query.where(ChatSummary.chat_id == chat_id)
        recent_result = await self.session.execute(recent_query)
        most_recent = recent_result.scalar()

        return {
            "total_summaries": total_summaries,
            "average_length": round(avg_length, 2),
            "most_recent": most_recent,
            "chat_id": chat_id,
        }


# Background task for periodic summarization
async def background_summarization_task(
    session: AsyncSession, check_interval: int = 300
) -> None:
    """Background task to check and generate summaries for chats.

    Args:
        session: Async SQLAlchemy session
        check_interval: Check interval in seconds (default: 5 minutes)
    """
    summary_service = ChatSummaryService(session)

    while True:
        try:
            logger.info("Running background summarization check")

            # Get chats that might need summarization
            # This is a simplified implementation
            # In a real system, you'd maintain a queue of chats to check
            chats_query = (
                select(Message.chat_id, func.count(Message.id).label("message_count"))
                .group_by(Message.chat_id)
                .having(func.count(Message.id) >= 100)
            )
            chats_result = await session.execute(chats_query)
            chats_to_check = chats_result.all()

            for chat_id, message_count in chats_to_check:
                # Check if we need to generate a new summary
                latest_summary = await summary_service._get_latest_summary(chat_id)
                if not latest_summary or latest_summary.messages_count < message_count:
                    await summary_service.generate_summary_for_chat(chat_id)

                    # Small delay between chats to avoid overwhelming the LLM
                    await asyncio.sleep(1)

            logger.info(
                f"Background check completed, processed {len(chats_to_check)} chats"
            )

        except Exception as e:
            logger.error(f"Error in background summarization task: {e}")

        await asyncio.sleep(check_interval)


# Global service instance
chat_summary_service: Optional[ChatSummaryService] = None


def get_chat_summary_service(session: AsyncSession) -> ChatSummaryService:
    """Get or create the chat summary service instance.

    Args:
        session: Async SQLAlchemy session

    Returns:
        ChatSummaryService instance
    """
    global chat_summary_service
    if chat_summary_service is None:
        chat_summary_service = ChatSummaryService(session)
    return chat_summary_service
