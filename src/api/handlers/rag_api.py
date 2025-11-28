import json
import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional, TypedDict, cast

from aiohttp import web

from src.core.middleware.auth import get_unified_auth
from src.core.types.shared_types import SearchStrategy

if TYPE_CHECKING:
    from src.core.types.rag_types import RAGSearchResult


"""
Direct RAG API endpoints for PRP-011 integration
Provides REST API access to RAG functionality separate from bot commands"""


# TypedDict definitions for API requests and responses
class RAGSearchRequest(TypedDict, total=False):
    """RAG search request body."""

    query: str
    max_results: int
    strategy: SearchStrategy


class RAGSearchResponse(TypedDict):
    """RAG search response body."""

    success: bool
    results: list[dict[str, Any]]
    query: str
    strategy: str
    total_results: int


class RAGKnowledgeRequest(TypedDict, total=False):
    """RAG knowledge query request body."""

    query: str
    max_results: int


class RAGKnowledgeResponse(TypedDict):
    """RAG knowledge query response body."""

    success: bool
    response: str
    sources: list[dict[str, Any]]
    query: str
    strategy: str


class RAGLearnRequest(TypedDict, total=False):
    """RAG learn request body."""

    content: str
    metadata: dict[str, Any]


class RAGHealthResponse(TypedDict):
    """RAG health check response body."""

    status: str
    services: dict[str, bool]
    knowledge_base_size: int
    initialized: bool
    timestamp: str


logger = logging.getLogger(__name__)


class RAGHandler:
    """RAG handler with access to basic RAG service."""

    def __init__(self) -> None:
        self.basic_rag_service: Optional[Any] = None
        self._initialized = False

    async def _ensure_initialized(self) -> None:
        """Initialize RAG services if not already done."""
        if not self._initialized:
            try:
                # Initialize basic RAG service
                from src.memory.search.rag_service import RAGService

                self.basic_rag_service = RAGService()
                await self.basic_rag_service.initialize()

                self._initialized = True
                logger.info("RAG service initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize RAG service: {e}")
                # Set to None if initialization fails
                self.basic_rag_service = None
                self._initialized = True  # Mark as attempted


def get_rag_handler() -> RAGHandler:
    """Get RAG handler instance."""
    return RAGHandler()


def get_master_key_from_app(app: web.Application) -> Optional[str]:
    """Extract master key from app with proper typing."""
    if hasattr(app, "master_key"):
        master_key = getattr(app, "master_key", None)
        return str(master_key) if master_key else None
    if hasattr(app, "config") and hasattr(app.config, "master_key"):
        master_key = getattr(app.config, "master_key", None)
        return str(master_key) if master_key else None
    if hasattr(app, "config_dict") and app.config_dict:
        master_key = cast("dict[str, Any]", app.config_dict).get("master_key")
        return str(master_key) if master_key else None
    return None


async def rag_search_handler(_request: web.Request) -> web.Response:
    """
    POST /api/rag/search - Direct RAG search endpoint

    Request body:
    {
        "query": "search query",
        "max_results": 5,
        "strategy": "hybrid"
    }

    Response:
    {
        "success": true,
        "results": [...],
        "query": "...",
        "strategy": "..."
    }
    """
    # Authentication check (optional for API endpoints)
    unified_auth = get_unified_auth()
    headers = dict(_request.headers)
    query_params = dict(_request.rel_url.query)

    # Allow admin or API key access
    is_auth, _, _ = await unified_auth.authenticate_request(
        headers=headers,
        query_params=query_params,
        allow_master_key=True,
        master_key=get_master_key_from_app(_request.app),
    )

    if not is_auth:
        return web.json_response(
            {
                "error": "Authentication required",
                "message": "Provide API key or admin credentials",
            },
            status=401,
        )

    try:
        # Parse request body with proper typing
        data: dict[str, Any] = await _request.json()
        query: str = data.get("query", "")
        max_results: int = int(data.get("max_results", 5))
        data.get("strategy", "hybrid")

        if not query:
            return web.json_response(
                {"error": "Missing required field: query"}, status=400
            )

        # Get RAG handler and perform search
        rag_handler = get_rag_handler()
        await rag_handler._ensure_initialized()

        # Use basic RAG service
        if rag_handler.basic_rag_service:
            basic_results: list[
                RAGSearchResult
            ] = await rag_handler.basic_rag_service.search(query, n_results=max_results)

            # Format results for API response
            formatted_results = [
                {
                    "id": result.get("id", ""),
                    "content": result.get("content", ""),
                    "metadata": result.get("metadata", {}),
                    "similarity": result.get("similarity", 0.0),
                    "score": result.get("final_score", 0.0),
                    "source": "vector",
                }
                for result in basic_results
            ]

            return web.json_response(
                {
                    "success": True,
                    "results": formatted_results,
                    "query": query,
                    "strategy": "basic",
                    "total_results": len(formatted_results),
                }
            )

        return web.json_response({"error": "RAG service unavailable"}, status=503)

    except json.JSONDecodeError:
        return web.json_response({"error": "Invalid JSON in request body"}, status=400)
    except Exception as e:
        logger.error(f"RAG search API error: {e}")
        return web.json_response({"error": f"Search failed: {e!s}"}, status=500)


async def rag_knowledge_handler(_request: web.Request) -> web.Response:
    """
    POST /api/rag/knowledge - Query knowledge base

    Request body:
    {
        "query": "knowledge query",
        "max_results": 3
    }

    Response:
    {
        "success": true,
        "response": "...",
        "sources": [...],
        "query": "..."
    }
    """
    # Authentication
    unified_auth = get_unified_auth()
    headers = dict(_request.headers)
    query_params = dict(_request.rel_url.query)

    is_auth, _, _ = await unified_auth.authenticate_request(
        headers=headers,
        query_params=query_params,
        allow_master_key=True,
        master_key=get_master_key_from_app(_request.app),
    )

    if not is_auth:
        return web.json_response({"error": "Authentication required"}, status=401)

    try:
        data: dict[str, Any] = await _request.json()
        query: str = data.get("query", "")
        max_results: int = int(data.get("max_results", 3))

        if not query:
            return web.json_response(
                {"error": "Missing required field: query"}, status=400
            )

        # Get RAG handler
        rag_handler = get_rag_handler()
        await rag_handler._ensure_initialized()

        # Query knowledge base using basic RAG
        if rag_handler.basic_rag_service:
            results: list[RAGSearchResult] = await rag_handler.basic_rag_service.search(
                query, n_results=max_results
            )

            if results:
                # Combine content from multiple results
                knowledge_text = "\n\n".join(
                    [result.get("content", "")[:300] + "..." for result in results]
                )

                # Format sources for response
                sources = [
                    {
                        "id": result.get("id", ""),
                        "content": result.get("content", ""),
                        "metadata": result.get("metadata", {}),
                        "similarity": result.get("similarity", 0.0),
                    }
                    for result in results
                ]

                return web.json_response(
                    {
                        "success": True,
                        "response": knowledge_text,
                        "sources": sources,
                        "query": query,
                        "strategy": "basic",
                    }
                )

        return web.json_response(
            {"success": False, "error": "No knowledge found", "query": query},
            status=404,
        )

    except Exception as e:
        logger.error(f"Knowledge API error: {e}")
        return web.json_response(
            {"error": f"Knowledge query failed: {e!s}"}, status=500
        )


async def rag_learn_handler(_request: web.Request) -> web.Response:
    """
    POST /api/rag/learn - Add information to knowledge base

    Request body:
    {
        "content": "information to learn",
        "metadata": {"category": "technology", "topic": "..."}
    }

    Response:
    {
        "success": true,
        "document_id": "...",
        "message": "Successfully learned"
    }
    """
    # Authentication (admin only for learning)
    unified_auth = get_unified_auth()
    headers = dict(_request.headers)
    query_params = dict(_request.rel_url.query)

    is_auth, auth_user_id, auth_method = await unified_auth.authenticate_request(
        headers=headers,
        query_params=query_params,
        allow_master_key=True,
        master_key=get_master_key_from_app(_request.app),
    )

    if not is_auth or auth_method not in ["admin_id", "master_key"]:
        return web.json_response(
            {"error": "Admin access required for learning"}, status=403
        )

    try:
        data: dict[str, Any] = await _request.json()
        content: str = data.get("content", "")
        metadata: dict[str, Any] = data.get("metadata", {})

        if not content or len(content) < 10:
            return web.json_response(
                {"error": "Content too short (minimum 10 characters)"}, status=400
            )

        # Get RAG handler
        rag_handler = get_rag_handler()
        await rag_handler._ensure_initialized()

        if rag_handler.basic_rag_service:
            # Generate document ID
            doc_id = str(uuid.uuid4())[:8]

            # Add to metadata
            metadata.update(
                {
                    "created_by": auth_user_id,
                    "source": "api_endpoint",
                    "created_at": datetime.now().isoformat(),
                }
            )

            success = await rag_handler.basic_rag_service.add_document(
                doc_id=doc_id, content=content, metadata=metadata
            )

            if success:
                return web.json_response(
                    {
                        "success": True,
                        "document_id": doc_id,
                        "message": "Successfully learned",
                        "content_length": len(content),
                    }
                )
            else:
                return web.json_response(
                    {"error": "Failed to add document to knowledge base"}, status=500
                )

        return web.json_response(
            {"error": "RAG learning service unavailable"}, status=503
        )

    except Exception as e:
        logger.error(f"Learn API error: {e}")
        return web.json_response({"error": f"Learning failed: {e!s}"}, status=500)


async def rag_health_handler(_request: web.Request) -> web.Response:
    """
    GET /api/rag/health - RAG system health check

    Response:
    {
        "status": "healthy",
        "services": {...},
        "knowledge_base_size": 123,
        "uptime": "..."
    }
    """
    try:
        rag_handler = get_rag_handler()
        await rag_handler._ensure_initialized()

        # Check service health
        services_status: dict[str, bool] = {
            "basic_rag": rag_handler.basic_rag_service is not None,
        }

        # Get knowledge base size
        kb_size = 0
        if rag_handler.basic_rag_service:
            try:
                docs: list[
                    RAGSearchResult
                ] = await rag_handler.basic_rag_service.get_all_documents()
                kb_size = len(docs)
            except Exception:
                kb_size = 0

        # Determine overall health
        all_services_healthy = all(services_status.values())
        status = "healthy" if all_services_healthy else "degraded"

        return web.json_response(
            {
                "status": status,
                "services": services_status,
                "knowledge_base_size": kb_size,
                "initialized": rag_handler._initialized,
                "timestamp": datetime.now().isoformat(),
            }
        )

    except Exception as e:
        logger.error(f"RAG health check error: {e}")
        return web.json_response(
            {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            },
            status=503,
        )
