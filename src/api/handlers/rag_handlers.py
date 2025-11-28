"""
RAG Command Handlers for Telegram Bot Integration
===============================================

Provides aiogram-based command handlers for RAG (Retrieval-Augmented Generation) functionality.
Implements semantic search, knowledge base queries, learning, and analytics commands.

Commands:
- /search <query> - Semantic search through memories and documents
- /knowledge <query> - Query knowledge base with intelligent responses
- /learn <content> - Add information to knowledge base (admin only)
- /rag_analytics - Show RAG system performance metrics (admin only)
"""

import logging
import os
import uuid
from typing import Any, Optional, TypedDict, Union, cast

from aiogram import Dispatcher, Router, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.core.services.rag_service import RAGService

# Compatibility type for RAGService results


class RAGServiceSearchResult(TypedDict, total=False):
    """Result from RAGService.search() - compatibility type."""

    id: str
    content: str
    metadata: dict[str, Any]
    similarity: float
    final_score: float
    ranking_factors: dict[str, float]
    source: str
    created_at: float
    updated_at: Optional[float]
    # Also support legacy fields
    distance: float
    relevance_score: float


logger = logging.getLogger(__name__)

# Create router for RAG commands
router = Router()

# Load admin IDs with legacy support
# Support for new TG_ADMIN_IDS with fallback to legacy ADMIN_IDS
admin_ids_env = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS", "")
ADMIN_IDS = {int(x.strip()) for x in admin_ids_env.split(",") if x.strip()}

# Global RAG service instance
_rag_service: Union[RAGService, None] = None

# Pagination state for search results
_search_pagination: dict[
    int, dict[str, Union[str, int, list[RAGServiceSearchResult]]]
] = {}


async def get_rag_service() -> RAGService:
    """Get or create RAG service singleton."""
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
        await _rag_service.initialize()
    return _rag_service


def format_search_results(
    results: list[RAGServiceSearchResult], query: str, page: int = 1, page_size: int = 3
) -> str:
    """Format search results for display with pagination."""
    if not results:
        return f"🔍 <b>No Results Found</b>\n\nNo relevant information found for: <i>{query}</i>"

    # Calculate pagination
    total_results = len(results)
    total_pages = (total_results + page_size - 1) // page_size
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    page_results = results[start_idx:end_idx]

    response = "🔍 <b>Search Results</b>\n\n"
    response += f"<i>Query:</i> {query}\n"
    response += (
        f"<i>Results:</i> {total_results} found (showing page {page}/{total_pages})\n\n"
    )

    for i, result in enumerate(page_results, start=start_idx + 1):
        content = result.get("content", "")
        similarity = result.get("similarity", 0.0)
        distance = result.get("distance", 0.0)
        relevance_score = result.get("relevance_score", 0.0)
        metadata = result.get("metadata", {})

        # Use available relevance metrics in order of preference
        if relevance_score > 0:
            relevance = relevance_score
        elif similarity > 0:
            relevance = similarity
        else:
            # Calculate relevance score from distance (lower distance = higher relevance)
            relevance = max(0.0, min(1.0, 1.0 - distance))

        # Truncate content for display
        if len(content) > 250:
            content = content[:250] + "..."

        response += f"📌 <b>Result {i}</b> (Relevance: {relevance:.2f})\n"
        response += f"{content}\n"

        # Add metadata info
        if metadata:
            source = metadata.get("source", "unknown")
            category = metadata.get("category", "general")
            response += f"<small>Source: {source} | Category: {category}</small>\n"

        response += "\n"

    return response


def create_pagination_keyboard(
    query: str, current_page: int, total_pages: int, user_id: int
) -> InlineKeyboardMarkup:
    """Create inline keyboard for pagination."""
    _ = query  # Query available for future callback_data usage
    keyboard = []

    # Navigation row
    nav_buttons = []

    if current_page > 1:
        nav_buttons.append(
            InlineKeyboardButton(
                text="⬅️ Previous", callback_data=f"rag_search_prev_{user_id}"
            )
        )

    nav_buttons.append(
        InlineKeyboardButton(text=f"{current_page}/{total_pages}", callback_data="noop")
    )

    if current_page < total_pages:
        nav_buttons.append(
            InlineKeyboardButton(
                text="Next ➡️", callback_data=f"rag_search_next_{user_id}"
            )
        )

    if nav_buttons:
        keyboard.append(nav_buttons)

    # Action row
    keyboard.append(
        [
            InlineKeyboardButton(text="🔄 New Search", callback_data="rag_search_new"),
            InlineKeyboardButton(text="❌ Close", callback_data="rag_search_close"),
        ]
    )

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


@router.message(Command("search"))
async def cmd_search(message: types.Message) -> None:
    """Handle /search command for semantic search through memories."""
    # Extract query after /search
    query = message.text[len("/search") :].strip()

    if not query:
        await message.reply(
            "🔍 <b>Semantic Search</b>\n\n"
            "Search through my memories and knowledge base using semantic similarity.\n\n"
            "<b>Usage:</b>\n"
            "<code>/search your query here</code>\n\n"
            "<b>Examples:</b>\n"
            "<code>/search Python programming</code>\n"
            "<code>/search memories about friends</code>\n"
            "<code>/search important conversations</code>",
            parse_mode="HTML",
        )
        return

    try:
        rag_service = await get_rag_service()

        # Perform search
        results = await rag_service.search(
            query, n_results=15
        )  # Get more for pagination

        if not results:
            await message.reply(
                f"🔍 <b>No Results Found</b>\n\n"
                f"No relevant information found for: <i>{query}</i>\n\n"
                f"Try using different keywords or check your spelling.",
                parse_mode="HTML",
            )
            return

        # Store pagination state
        user_id = message.from_user.id
        _search_pagination[user_id] = {
            "query": query,
            "results": results,
            "current_page": 1,
            "page_size": 3,
        }

        # Format first page
        response = format_search_results(results, query, page=1, page_size=3)

        # Create pagination keyboard if more results
        total_pages = (len(results) + 3 - 1) // 3
        keyboard = (
            create_pagination_keyboard(query, 1, total_pages, user_id)
            if total_pages > 1
            else None
        )

        await message.reply(response, parse_mode="HTML", reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Search command error: {e}")
        await message.reply(
            f"🔍 <b>Search Error</b>\n\n"
            f"Failed to perform search: {e!s}\n\n"
            f"Please try again later.",
            parse_mode="HTML",
        )


@router.message(Command("knowledge"))
async def cmd_knowledge(message: types.Message) -> None:
    """Handle /knowledge command for knowledge base queries."""
    # Extract query after /knowledge
    query = message.text[len("/knowledge") :].strip()

    if not query:
        await message.reply(
            "📚 <b>Knowledge Base Query</b>\n\n"
            "Query my knowledge base for detailed answers and information.\n\n"
            "<b>Usage:</b>\n"
            "<code>/knowledge your question here</code>\n\n"
            "<b>Examples:</b>\n"
            "<code>/knowledge What is Python?</code>\n"
            "<code>/knowledge How do memories work?</code>\n"
            "<code>/knowledge Best programming practices</code>",
            parse_mode="HTML",
        )
        return

    try:
        rag_service = await get_rag_service()

        # Search knowledge base with fewer, more relevant results
        results = await rag_service.search(query, n_results=5)

        response = "📚 <b>Knowledge Base</b>\n\n"
        response += f"<i>Question:</i> {query}\n\n"

        if not results:
            response += "<b>No specific information found.</b>\n\n"
            response += "I don't have relevant information in my knowledge base to answer your question.\n\n"
            response += "<i>You can use /learn to teach me new information!</i>"
        else:
            response += "<b>Relevant Information:</b>\n"

            for i, result in enumerate(results[:3], 1):
                content = result.get("content", "")
                similarity = result.get("similarity", 0.0)
                distance = result.get("distance", 0.0)
                relevance_score = result.get("relevance_score", 0.0)
                metadata = result.get("metadata", {})

                # Use available relevance metrics in order of preference
                if relevance_score > 0:
                    relevance = relevance_score
                elif similarity > 0:
                    relevance = similarity
                else:
                    # Calculate relevance score from distance (lower distance = higher relevance)
                    relevance = max(0.0, min(1.0, 1.0 - distance))

                # Truncate content for display
                if len(content) > 300:
                    content = content[:300] + "..."

                response += f"\n{i}. <i>{content}</i>\n"
                response += f"<small>Relevance: {relevance:.2f}"

                if metadata:
                    source = metadata.get("source", "knowledge base")
                    response += f" | Source: {source}"

                response += "</small>\n"

            response += "\n💡 <i>Use /search for more comprehensive results</i>"

        await message.reply(response, parse_mode="HTML")

    except Exception as e:
        logger.error(f"Knowledge command error: {e}")
        await message.reply(
            f"📚 <b>Knowledge Error</b>\n\n"
            f"Failed to query knowledge base: {e!s}\n\n"
            f"Please try again later.",
            parse_mode="HTML",
        )


@router.message(Command("learn"))
async def cmd_learn(message: types.Message) -> None:
    """Handle /learn command to add information to knowledge base (admin only)."""
    # Check admin permissions
    if message.from_user.id not in ADMIN_IDS:
        await message.reply(
            "🚫 <b>Admin Only</b>\n\n"
            "The /learn command is only available to administrators.\n\n"
            "<i>If you're an admin, make sure your user ID is in the ADMIN_IDS environment variable.</i>",
            parse_mode="HTML",
        )
        return

    # Extract content after /learn
    content = message.text[len("/learn") :].strip()

    if not content:
        await message.reply(
            "🧠 <b>Learn New Information</b>\n\n"
            "Teach me new information to add to my knowledge base.\n\n"
            "<b>Usage:</b>\n"
            "<code>/learn The information you want me to learn</code>\n\n"
            "<b>Examples:</b>\n"
            "<code>/learn Python is a high-level programming language...</code>\n"
            "<code>/learn The capital of France is Paris</code>\n"
            "<code>/learn Best practices for clean code include...</code>\n\n"
            "<i>I'll analyze and store this information for future queries!</i>",
            parse_mode="HTML",
        )
        return

    if len(content) < 20:
        await message.reply(
            "🧠 <b>Content Too Short</b>\n\n"
            "Please provide at least 20 characters of information to learn.\n\n"
            "The content should be meaningful and informative.",
            parse_mode="HTML",
        )
        return

    try:
        rag_service = await get_rag_service()

        # Generate document ID with admin prefix
        doc_id = f"admin_{message.from_user.id}_{uuid.uuid4().hex[:8]}"

        # Prepare metadata
        metadata = {
            "source": "admin_command",
            "admin_id": message.from_user.id,
            "created_at": str(message.date),
            "message_id": message.message_id,
            "content_length": len(content),
        }

        # Add to knowledge base
        success = await rag_service.add_document(
            doc_id=doc_id, content=content, metadata=metadata
        )

        if success:
            response = "🧠 <b>Successfully Learned!</b>\n\n"
            response += f"<i>Document ID:</i> <code>{doc_id}</code>\n"
            response += f"<i>Content length:</i> {len(content)} characters\n"
            response += f"<i>Admin ID:</i> {message.from_user.id}\n"
            response += f"<i>Preview:</i> {content[:150]}{'...' if len(content) > 150 else ''}\n\n"
            response += "✅ I've added this information to my knowledge base and can use it to answer future questions!"

            await message.reply(response, parse_mode="HTML")
        else:
            await message.reply(
                "🧠 <b>Learning Failed</b>\n\n"
                "Failed to add information to knowledge base. Please try again later.",
                parse_mode="HTML",
            )

    except Exception as e:
        logger.error(f"Learn command error: {e}")
        await message.reply(
            f"🧠 <b>Learning Error</b>\n\n"
            f"Failed to learn: {e!s}\n\n"
            f"Please try again later.",
            parse_mode="HTML",
        )


@router.message(Command("rag_analytics"))
async def cmd_rag_analytics(message: types.Message) -> None:
    """Handle /rag_analytics command to show RAG system performance metrics (admin only)."""
    # Check admin permissions
    if message.from_user.id not in ADMIN_IDS:
        await message.reply(
            "🚫 <b>Admin Only</b>\n\n"
            "The /rag_analytics command is only available to administrators.\n\n"
            "<i>If you're an admin, make sure your user ID is in the ADMIN_IDS environment variable.</i>",
            parse_mode="HTML",
        )
        return

    try:
        rag_service = await get_rag_service()
        health_metrics = await rag_service.health_check()

        response = "📊 <b>RAG System Analytics</b>\n\n"

        # Service Health Status
        response += "<b>🔧 Service Health:</b>\n"
        status_icon = "✅" if rag_service.initialized else "❌"
        response += f"• RAG Service: {status_icon} {'Initialized' if rag_service.initialized else 'Not Initialized'}\n"

        chromadb_icon = "✅" if rag_service.client is not None else "❌"
        response += f"• ChromaDB: {chromadb_icon} {'Available' if rag_service.client is not None else 'Unavailable'}\n"

        collection_icon = "✅" if rag_service.collection is not None else "❌"
        response += f"• Collection: {collection_icon} {'Ready' if rag_service.collection is not None else 'Not Ready'}\n"

        doc_count = health_metrics.get("document_count", 0)
        response += f"• Documents: {doc_count:,} stored\n\n"

        # Performance Metrics from RAGMetrics
        response += "<b>📈 Performance Metrics:</b>\n"
        response += f"• Total queries: {health_metrics.get('total_queries', 0)}\n"
        response += (
            f"• Cache hit rate: {health_metrics.get('cache_hit_rate', 0.0):.1%}\n"
        )
        response += f"• Average response time: {health_metrics.get('average_response_time', 0.0):.3f}s\n"
        response += f"• Average relevance score: {health_metrics.get('average_relevance_score', 0.0):.3f}\n\n"

        # System Information
        response += "<b>[INFO] System Information:</b>\n"
        response += (
            f"• Service initialized: {'Yes' if rag_service.initialized else 'No'}\n"
        )
        response += f"• Vector dimension: {health_metrics.get('vector_dimension', 0)}\n"
        response += f"• Error rate: {health_metrics.get('error_rate', 0.0):.1%}\n\n"

        # Admin Actions
        response += "<b>🔧 Admin Actions:</b>\n"
        response += "• Use /learn to add new information\n"
        response += "• Use /search to test search functionality\n"
        response += "• Use /knowledge to query the base\n\n"

        response += (
            f"<small>Last updated: {message.date.strftime('%Y-%m-%d %H:%M:%S')}</small>"
        )

        await message.reply(response, parse_mode="HTML")

    except Exception as e:
        logger.error(f"RAG analytics command error: {e}")
        await message.reply(
            f"📊 <b>Analytics Error</b>\n\n"
            f"Failed to get analytics: {e!s}\n\n"
            f"Please try again later.",
            parse_mode="HTML",
        )


# Callback handlers for pagination
@router.callback_query(lambda c: c.data.startswith("rag_search_"))
async def handle_search_pagination(callback: types.CallbackQuery) -> None:
    """Handle search pagination callbacks."""
    user_id = callback.from_user.id
    action_parts = callback.data.split("_")

    # Remove "rag_search" prefix
    action_parts = action_parts[2:]
    action = action_parts[0]

    # Check if user has active search
    if user_id not in _search_pagination:
        await callback.answer(
            "❌ Search session expired. Please start a new search.", show_alert=True
        )
        return

    search_state = _search_pagination[user_id]
    query = cast("str", search_state["query"])
    results = cast("list[RAGServiceSearchResult]", search_state["results"])
    current_page = cast("int", search_state["current_page"])
    page_size = cast("int", search_state["page_size"])
    total_pages = (len(results) + page_size - 1) // page_size

    if action == "prev":
        new_page = max(1, current_page - 1)
    elif action == "next":
        new_page = min(total_pages, current_page + 1)
    elif action == "new":
        # Clear search state and prompt for new search
        del _search_pagination[user_id]
        await callback.message.edit_text(
            "🔍 <b>Ready for New Search</b>\n\n"
            "Use /search followed by your query to start a new search.",
            parse_mode="HTML",
        )
        await callback.answer()
        return
    elif action == "close":
        # Clear search state and close
        del _search_pagination[user_id]
        await callback.message.delete()
        await callback.answer()
        return
    else:
        await callback.answer("❌ Invalid action", show_alert=True)
        return

    if new_page != current_page:
        # Update page state
        search_state["current_page"] = new_page

        # Format new page
        response = format_search_results(
            results, query, page=new_page, page_size=page_size
        )
        keyboard = create_pagination_keyboard(query, new_page, total_pages, user_id)

        await callback.message.edit_text(
            response, parse_mode="HTML", reply_markup=keyboard
        )
        await callback.answer()
    else:
        await callback.answer()


# Helper function to register all RAG commands
def register_rag_handlers(dispatcher: Dispatcher) -> None:
    """Register RAG command handlers with the dispatcher."""
    dispatcher.include_router(router)


# Export router for inclusion in main bot
__all__ = ["register_rag_handlers", "router"]
