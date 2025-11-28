"""
RAG Service Implementation
=========================

Retrieval-Augmented Generation service for document-based responses.
Implements PRP-006 RAG System functionality."""

import logging
import time
from typing import Any, Optional, cast

from src.core.types.rag_types import (
    ChromaClient,
    ChromaCollection,
    ChromaDBGetResult,
    ChromaDBResult,
    RAGMetrics,
    RAGSearchResult,
)

try:
    import chromadb
    from chromadb.config import Settings
except ImportError:
    chromadb = None  # type: ignore
    Settings = None  # type: ignore

logger = logging.getLogger(__name__)


class RAGService:
    """Retrieval-Augmented Generation service for document search and responses."""

    def __init__(self) -> None:
        """Initialize RAG service with ChromaDB."""
        self.client: Optional[ChromaClient] = None
        self.collection: Optional[ChromaCollection] = None
        self.initialized: bool = False

    async def initialize(self) -> None:
        """Initialize ChromaDB client and collection."""
        if not chromadb:
            logger.warning("ChromaDB not available, RAG service running in mock mode")
            self.initialized = True
            return

        try:
            # Initialize ChromaDB client with external library isolation
            raw_client = chromadb.Client(
                Settings(persist_directory="./data/chroma", anonymized_telemetry=False)
            )
            self.client = cast("ChromaClient", raw_client)

            # Create or get collection
            collection_metadata: dict[str, str] = {"hnsw:space": "cosine"}
            self.collection = self.client.get_or_create_collection(
                name="documents", metadata=collection_metadata
            )

            self.initialized = True
            logger.info("RAG service initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize RAG service: {e}")
            self.initialized = False

    async def add_document(
        self, doc_id: str, content: str, metadata: Optional[dict] = None
    ) -> bool:
        """Add a document to the RAG collection.

        Args:
            doc_id: Document identifier
            content: Document content
            metadata: Union document metadata

        Returns:
            True if document added successfully
        """
        if not self.initialized:
            await self.initialize()

        if not self.collection:
            logger.warning("RAG collection not available")
            return False

        try:
            # Add document to collection
            self.collection.add(
                documents=[content], ids=[doc_id], metadatas=[metadata or {}]
            )

            logger.info(f"Added document {doc_id} to RAG collection")
            return True

        except Exception as e:
            logger.error(f"Failed to add document {doc_id}: {e}")
            return False

    async def search(self, query: str, n_results: int = 5) -> list[RAGSearchResult]:
        """Search for relevant documents.

        Args:
            query: Search query
            n_results: Number of results to return

        Returns:
            List of search results with documents and metadata
        """
        if not self.initialized:
            await self.initialize()

        if not self.collection:
            logger.warning("RAG collection not available")
            return []

        try:
            # Query collection with protocol typing
            raw_results = self.collection.query(
                query_texts=[query], n_results=n_results
            )

            # Format results with proper type checking
            formatted_results: list[RAGSearchResult] = []
            if (
                isinstance(raw_results, dict)
                and "ids" in raw_results
                and isinstance(raw_results["ids"], list)
                and len(raw_results["ids"]) > 0
                and isinstance(raw_results["ids"][0], list)
            ):
                results = cast("ChromaDBResult", raw_results)
                for i, doc_id in enumerate(results["ids"][0]):
                    content = ""
                    metadata: dict[str, Any] = {}
                    distance = 0.0
                    similarity = 0.0

                    # Extract content safely
                    if (
                        results.get("documents")
                        and isinstance(results["documents"], list)
                        and len(results["documents"]) > 0
                        and isinstance(results["documents"][0], list)
                        and i < len(results["documents"][0])
                        and isinstance(results["documents"][0][i], str)
                    ):
                        content = results["documents"][0][i]

                    # Extract metadata safely
                    if (
                        results.get("metadatas")
                        and isinstance(results["metadatas"], list)
                        and len(results["metadatas"]) > 0
                        and isinstance(results["metadatas"][0], list)
                        and i < len(results["metadatas"][0])
                        and isinstance(results["metadatas"][0][i], dict)
                    ):
                        metadata = results["metadatas"][0][i]

                    # Extract distance safely
                    if (
                        results.get("distances")
                        and isinstance(results["distances"], list)
                        and len(results["distances"]) > 0
                        and isinstance(results["distances"][0], list)
                        and i < len(results["distances"][0])
                        and isinstance(results["distances"][0][i], (int, float))
                    ):
                        distance = float(results["distances"][0][i])
                        # Convert distance to similarity (cosine similarity)
                        similarity = 1.0 - distance

                    # Extract created_at safely
                    created_at_value = metadata.get("created_at", 0.0)
                    created_at = (
                        float(created_at_value)
                        if isinstance(created_at_value, (int, float, str))
                        else 0.0
                    )

                    # Extract updated_at safely
                    updated_at_value = metadata.get("updated_at")
                    updated_at = (
                        float(updated_at_value)
                        if isinstance(updated_at_value, (int, float, str))
                        else None
                    )

                    result: RAGSearchResult = {
                        "id": str(doc_id),
                        "content": content,
                        "metadata": metadata,
                        "similarity": similarity,
                        "final_score": similarity,
                        "ranking_factors": {"semantic_similarity": similarity},
                        "source": "vector",
                        "created_at": created_at,
                        "updated_at": updated_at,
                    }
                    formatted_results.append(result)

            return formatted_results

        except Exception as e:
            logger.error(f"Failed to search RAG collection: {e}")
            return []

    async def delete_document(self, doc_id: str) -> bool:
        """Delete a document from the collection.

        Args:
            doc_id: Document identifier

        Returns:
            True if document deleted successfully
        """
        if not self.collection:
            return False

        try:
            self.collection.delete(ids=[doc_id])
            logger.info(f"Deleted document {doc_id} from RAG collection")
            return True

        except Exception as e:
            logger.error(f"Failed to delete document {doc_id}: {e}")
            return False

    async def get_all_documents(self) -> list[RAGSearchResult]:
        """Get all documents from the collection.

        Returns:
            List of all documents
        """
        if not self.initialized or not self.collection:
            return []

        try:
            # Get all documents with protocol typing
            raw_result = self.collection.get()

            documents: list[RAGSearchResult] = []

            if (
                isinstance(raw_result, dict)
                and "ids" in raw_result
                and isinstance(raw_result["ids"], list)
            ):
                result = cast("ChromaDBGetResult", raw_result)
                for i, doc_id in enumerate(result["ids"]):
                    content = ""
                    metadata: dict[str, Any] = {}

                    # Extract content safely
                    if (
                        result.get("documents")
                        and isinstance(result["documents"], list)
                        and i < len(result["documents"])
                        and isinstance(result["documents"][i], str)
                    ):
                        content = result["documents"][i]

                    # Extract metadata safely
                    if (
                        result.get("metadatas")
                        and isinstance(result["metadatas"], list)
                        and i < len(result["metadatas"])
                        and isinstance(result["metadatas"][i], dict)
                    ):
                        metadata = result["metadatas"][i]

                    # Extract created_at safely
                    created_at_value = metadata.get("created_at", 0.0)
                    created_at = (
                        float(created_at_value)
                        if isinstance(created_at_value, (int, float, str))
                        else 0.0
                    )

                    # Extract updated_at safely
                    updated_at_value = metadata.get("updated_at")
                    updated_at = (
                        float(updated_at_value)
                        if isinstance(updated_at_value, (int, float, str))
                        else None
                    )

                    doc: RAGSearchResult = {
                        "id": str(doc_id),
                        "content": content,
                        "metadata": metadata,
                        "similarity": 1.0,  # Perfect match for self-document retrieval
                        "final_score": 1.0,
                        "ranking_factors": {"semantic_similarity": 1.0},
                        "source": "vector",
                        "created_at": created_at,
                        "updated_at": updated_at,
                    }
                    documents.append(doc)

            return documents
        except Exception as e:
            logger.error(f"Failed to get all documents: {e}")
            return []

    async def health_check(self) -> RAGMetrics:
        """Check RAG service health.

        Returns:
            Health status dictionary
        """
        document_count = 0
        if self.collection:
            try:
                # Get document count with protocol typing
                raw_result = self.collection.get()
                if (
                    isinstance(raw_result, dict)
                    and "ids" in raw_result
                    and isinstance(raw_result["ids"], list)
                ):
                    result = cast("ChromaDBGetResult", raw_result)
                    document_count = len(result["ids"])
            except Exception:
                document_count = 0

        return {
            "total_queries": 0,  # Not tracked in basic RAG service
            "cache_hit_rate": 0.0,  # Not applicable for basic RAG service
            "average_response_time": 0.0,  # Not tracked in basic RAG service
            "average_relevance_score": 0.0,  # Not tracked in basic RAG service
            "document_count": document_count,
            "vector_dimension": 0,  # Not known without embedding service
            "knowledge_graph_nodes": 0,  # Not applicable for basic RAG service
            "knowledge_graph_edges": 0,  # Not applicable for basic RAG service
            "context_optimizations": 0,  # Not applicable for basic RAG service
            "error_rate": 0.0,  # Not tracked in basic RAG service
            "last_updated": time.time(),
        }


# Singleton instance
_rag_service = None


async def get_rag_service() -> RAGService:
    """Get or create RAG service singleton."""
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
        await _rag_service.initialize()
    return _rag_service
