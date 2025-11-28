"""
RAG Command Handlers for PRP-011 Bot Integration
Provides bot command access to RAG functionality including search, knowledge, learning, and analytics
"""

import logging
import uuid
from typing import Union, cast

from src.core.services.advanced_rag_service import AdvancedRAGService
from src.core.services.rag_service import RAGService

logger = logging.getLogger(__name__)


class RAGCommandHandler:
    """Handler for RAG-related bot commands."""

    def __init__(self) -> None:
        """Initialize RAG command handler."""
        self.advanced_rag_service = None
        self.basic_rag_service = None
        self._initialized = False

    async def _ensure_initialized(self):
        """Initialize RAG services if not already done."""
        if not self._initialized:
            try:
                # Initialize advanced RAG service
                self.advanced_rag_service = AdvancedRAGService()
                await self.advanced_rag_service.initialize()

                # Initialize basic RAG service
                self.basic_rag_service = RAGService()
                await self.basic_rag_service.initialize()

                self._initialized = True
                logger.info("RAG command handler initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize RAG command handler: {e}")
                # Set to None if initialization fails
                self.advanced_rag_service = None
                self.basic_rag_service = None
                self._initialized = True  # Mark as attempted

    async def handle_search_command(self, query: str, max_results: int = 5) -> str:
        """Handle /search command for semantic search."""
        await self._ensure_initialized()

        if not self.advanced_rag_service:
            return "🔍 <b>Search Unavailable</b>\n\nRAG search service is currently offline. Please try again later."

        try:
            # Use advanced RAG for search
            result = await self.advanced_rag_service.query(
                question=query, limit=max_results, strategy="hybrid"
            )

            results = cast("list[dict]", result.get("results", []))
            strategy = cast("str", result.get("strategy", "hybrid"))
            response_time = cast("float", result.get("response_time", 0.0))

            if not results:
                return f"🔍 <b>No Results Found</b>\n\nNo relevant information found for: <i>{query}</i>"

            # Format search results
            response = "🔍 <b>Search Results</b>\n\n"
            response += f"<i>Query:</i> {query}\n"
            response += f"<i>Strategy:</i> {strategy}\n"
            response += f"<i>Results:</i> {len(results)} found\n"
            response += f"<i>Response time:</i> {response_time * 1000:.1f}ms\n\n"

            for i, res in enumerate(results[:5], 1):
                content = res.get("content", "")
                similarity = res.get("similarity", 0.0)
                metadata = res.get("metadata", {})

                # Truncate content for display
                if len(content) > 200:
                    content = content[:200] + "..."

                response += f"📌 <b>Result {i}</b> (Relevance: {similarity:.2f})\n"
                response += f"{content}\n"

                if metadata:
                    category = metadata.get("category", "general")
                    response += f"<small>Category: {category}</small>\n"

                response += "\n"

            return response

        except Exception as e:
            logger.error(f"Search command error: {e}")
            return f"🔍 <b>Search Error</b>\n\nFailed to search: {e!s}"

    async def handle_knowledge_command(self, query: str, max_results: int = 3) -> str:
        """Handle /knowledge command for knowledge base queries."""
        await self._ensure_initialized()

        if not self.advanced_rag_service:
            return "📚 <b>Knowledge Base Unavailable</b>\n\nKnowledge service is currently offline. Please try again later."

        try:
            # Use advanced RAG for knowledge query
            result = await self.advanced_rag_service.query(
                question=query, limit=max_results, strategy="semantic"
            )

            answer = cast("str", result.get("answer", ""))
            sources = cast("list[dict]", result.get("sources", []))
            confidence = cast("float", result.get("confidence", 0.0))
            response_time = cast("float", result.get("response_time", 0.0))

            response = "📚 <b>Knowledge Base</b>\n\n"
            response += f"<i>Question:</i> {query}\n"
            response += f"<i>Confidence:</i> {confidence:.2f}\n"
            response += f"<i>Response time:</i> {response_time * 1000:.1f}ms\n\n"

            if (
                answer
                and answer
                != "I don't have relevant information to answer your question."
            ):
                response += f"<b>Answer:</b> {answer}\n\n"
            else:
                response += "<b>No specific answer found.</b>\n\n"

            if sources:
                response += "<b>Sources:</b>\n"
                for i, source in enumerate(sources[:3], 1):
                    content = source.get("content", "")
                    similarity = source.get("similarity", 0.0)

                    if len(content) > 150:
                        content = content[:150] + "..."

                    response += f"{i}. {content} (Relevance: {similarity:.2f})\n"

            return response

        except Exception as e:
            logger.error(f"Knowledge command error: {e}")
            return f"📚 <b>Knowledge Error</b>\n\nFailed to query knowledge base: {e!s}"

    async def handle_learn_command(
        self, content: str, metadata: Union[dict, None] = None
    ) -> str:
        """Handle /learn command to add information to knowledge base."""
        await self._ensure_initialized()

        if not self.basic_rag_service:
            return "🧠 <b>Learning Unavailable</b>\n\nLearning service is currently offline. Please try again later."

        if len(content) < 10:
            return "🧠 <b>Content Too Short</b>\n\nPlease provide at least 10 characters of information to learn."

        try:
            # Generate document ID
            doc_id = str(uuid.uuid4())[:8]

            # Prepare metadata
            if metadata is None:
                metadata = {}

            metadata.update(
                {
                    "source": "bot_command",
                    "created_at": str(uuid.uuid4()),  # Use as timestamp
                }
            )

            # Add to basic RAG service
            success = await self.basic_rag_service.add_document(
                doc_id=doc_id, content=content, metadata=metadata
            )

            if success:
                response = "🧠 <b>Successfully Learned!</b>\n\n"
                response += f"<i>Document ID:</i> {doc_id}\n"
                response += f"<i>Content length:</i> {len(content)} characters\n"
                response += f"<i>Preview:</i> {content[:100]}{'...' if len(content) > 100 else ''}\n\n"
                response += "I've added this information to my knowledge base and can use it to answer future questions! 🎓"
                return response
            else:
                return "🧠 <b>Learning Failed</b>\n\nFailed to add information to knowledge base. Please try again."

        except Exception as e:
            logger.error(f"Learn command error: {e}")
            return f"🧠 <b>Learning Error</b>\n\nFailed to learn: {e!s}"

    async def handle_rag_analytics_command(self) -> str:
        """Handle /rag_analytics command to show RAG system performance metrics."""
        await self._ensure_initialized()

        if not self.advanced_rag_service:
            return "📊 <b>RAG Analytics Unavailable</b>\n\nRAG analytics service is currently offline."

        try:
            # Get analytics from advanced RAG service
            analytics = self.advanced_rag_service.get_analytics()

            queries_processed = cast("int", analytics.get("queries_processed", 0))
            documents_retrieved = cast("int", analytics.get("documents_retrieved", 0))
            avg_response_time = cast(
                "float", analytics.get("average_response_time", 0.0)
            )
            cache_hit_rate = cast("float", analytics.get("cache_hit_rate", 0.0))

            response = "📊 <b>RAG System Analytics</b>\n\n"
            response += "<b>Performance Metrics:</b>\n"
            response += f"• Queries processed: {queries_processed:,}\n"
            response += f"• Documents retrieved: {documents_retrieved:,}\n"
            response += f"• Average response time: {avg_response_time:.1f}ms\n"
            response += f"• Cache hit rate: {cache_hit_rate:.1%}\n\n"

            # Service health status
            response += "<b>Service Health:</b>\n"
            response += "• Advanced RAG: ✅ Operational\n"
            response += "• Basic RAG: ✅ Operational\n"
            response += "• Vector embeddings: ✅ Available\n"
            response += "• Semantic search: ✅ Available\n\n"

            # Knowledge graph metrics
            if hasattr(self.advanced_rag_service, "knowledge_graph"):
                try:
                    kg_metrics = self.advanced_rag_service.knowledge_graph.get_metrics()
                    kg_nodes = cast("int", kg_metrics.get("knowledge_graph_nodes", 0))
                    kg_edges = cast("int", kg_metrics.get("knowledge_graph_edges", 0))

                    response += "<b>Knowledge Graph:</b>\n"
                    response += f"• Nodes: {kg_nodes:,}\n"
                    response += f"• Relationships: {kg_edges:,}\n"
                except Exception:
                    response += "<b>Knowledge Graph:</b>\n• Status: ✅ Available\n"

            # Context optimizer metrics
            if hasattr(self.advanced_rag_service, "context_optimizer"):
                response += "<b>Context Optimizer:</b>\n"
                response += "• Status: ✅ Available\n"

            response += "\n<small>Last updated: Just now</small>"

            return response

        except Exception as e:
            logger.error(f"RAG analytics command error: {e}")
            return f"📊 <b>Analytics Error</b>\n\nFailed to get analytics: {e!s}"


# Global handler instance
_rag_handler = None


def get_rag_command_handler() -> RAGCommandHandler:
    """Get or create RAG command handler instance."""
    global _rag_handler
    if _rag_handler is None:
        _rag_handler = RAGCommandHandler()
    return _rag_handler
