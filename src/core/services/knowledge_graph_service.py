"""Knowledge Graph Service for PRP-011.

Implements knowledge graph functionality for structured knowledge representation,
entity extraction, relationship mapping, and knowledge base management."""

import logging
import re
import time
from typing import Literal, Optional, TypedDict

from src.core.types.rag_types import (
    KnowledgeGraphEdge,
    KnowledgeGraphNode,
    KnowledgeGraphQuery,
    MetadataDict,
    RAGMetrics,
)


class ExtractedEntity(TypedDict, total=True):
    """Typed entity extracted from text."""

    text: str
    type: str
    start: int
    end: int
    confidence: float


class ExtractedRelationship(TypedDict, total=True):
    """Typed relationship extracted from text."""

    source: ExtractedEntity
    target: ExtractedEntity
    type: str
    confidence: float
    context: str


class DocumentProcessingResult(TypedDict, total=True):
    """Result of document processing."""

    document_id: str
    entities_found: int
    relationships_found: int
    processing_time: float
    success: bool


class GraphExportData(TypedDict, total=True):
    """Exported graph data."""

    nodes: list[KnowledgeGraphNode]
    edges: list[KnowledgeGraphEdge]
    metadata: MetadataDict


class GraphImportResult(TypedDict, total=True):
    """Result of graph import."""

    nodes_imported: int
    edges_imported: int
    total_nodes: int
    total_edges: int


logger = logging.getLogger(__name__)


class EntityExtractor:
    """Service for extracting entities from text."""

    def __init__(self) -> None:
        """Initialize entity extractor."""
        # Simple entity patterns for demonstration
        self.patterns: dict[str, str] = {
            "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
            "url": r"https?://(?:[-\w.])+(?:[:\d]+)?(?:/(?:[\w/_.])*(?:\?(?:[\w&=%.])*)?(?:#(?:\w*))?)?",
            "date": (
                r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|"
                r"\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b"
            ),
            "time": r"\b\d{1,2}:\d{2}(?:\s*[AP]M)?\b",
            "phone": r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",
            "version": r"\b\d+\.\d+(?:\.\d+)?\b",
            "file_path": r"\b[\w/.-]+\.[a-zA-Z]{2,}\b",
        }

    async def extract_entities(self, text: str) -> list[ExtractedEntity]:
        """Extract entities from text using regex patterns."""
        entities: list[ExtractedEntity] = []

        for entity_type, pattern in self.patterns.items():
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                entity: ExtractedEntity = {
                    "text": match.group(),
                    "type": entity_type,
                    "start": match.start(),
                    "end": match.end(),
                    "confidence": 0.8,  # Basic confidence score
                }
                entities.append(entity)

        # Extract capitalized words as potential entities
        capitalized_words = re.finditer(r"\b[A-Z][a-zA-Z]+\b", text)
        for match in capitalized_words:
            if len(match.group()) > 2:  # Skip short words
                proper_entity: ExtractedEntity = {
                    "text": match.group(),
                    "type": "proper_noun",
                    "start": match.start(),
                    "end": match.end(),
                    "confidence": 0.6,
                }
                entities.append(proper_entity)

        return entities


class RelationshipMapper:
    """Service for mapping relationships between entities."""

    def __init__(self) -> None:
        """Initialize relationship mapper."""
        self.relationship_patterns: dict[str, list[str]] = {
            "contains": [
                r"(\w+)\s+contains\s+(\w+)",
                r"(\w+)\s+includes?\s+(\w+)",
                r"(\w+)\s+has\s+(\w+)",
            ],
            "part_of": [
                r"(\w+)\s+is\s+(?:a\s+)?part\s+of\s+(\w+)",
                r"(\w+)\s+belongs\s+to\s+(\w+)",
            ],
            "similar_to": [
                r"(\w+)\s+is\s+(?:a\s+)?(?:Union[similar, like])\s+to\s+(\w+)",
                r"(\w+)\s+resembles\s+(\w+)",
            ],
            "causes": [
                r"(\w+)\s+(?:causes?|leads\s+to)\s+(\w+)",
                r"(\w+)\s+results?\s+in\s+(\w+)",
            ],
            "enables": [
                r"(\w+)\s+(?:enables?|allows)\s+(\w+)",
                r"(\w+)\s+supports?\s+(\w+)",
            ],
        }

    async def extract_relationships(
        self, text: str, entities: list[ExtractedEntity]
    ) -> list[ExtractedRelationship]:
        """Extract relationships between entities from text."""
        relationships: list[ExtractedRelationship] = []
        entity_texts = {entity["text"].lower(): entity for entity in entities}

        for rel_type, patterns in self.relationship_patterns.items():
            for pattern in patterns:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    # Ensure we have enough capture groups
                    if match.lastindex is not None and match.lastindex >= 2:
                        source_group = match.group(1)
                        target_group = match.group(2)

                        if source_group is not None and target_group is not None:
                            source_text: str = source_group.lower()
                            target_text: str = target_group.lower()

                            # Check if both entities exist
                            if (
                                source_text in entity_texts
                                and target_text in entity_texts
                            ):
                                relationship: ExtractedRelationship = {
                                    "source": entity_texts[source_text],
                                    "target": entity_texts[target_text],
                                    "type": rel_type,
                                    "confidence": 0.7,
                                    "context": match.group(),
                                }
                                relationships.append(relationship)

        return relationships


class KnowledgeGraphService:
    """Service for managing knowledge graphs."""

    def __init__(self) -> None:
        """Initialize knowledge graph service."""
        self.nodes: dict[str, KnowledgeGraphNode] = {}
        self.edges: dict[str, KnowledgeGraphEdge] = {}
        self.entity_extractor = EntityExtractor()
        self.relationship_mapper = RelationshipMapper()
        self.analytics: MetadataDict = {
            "nodes_created": 0,
            "edges_created": 0,
            "queries_performed": 0,
            "average_query_time": 0.0,
        }
        self._nodes_created: int = 0
        self._edges_created: int = 0
        self._queries_performed: int = 0
        self._average_query_time: float = 0.0

    async def add_node(
        self,
        node_id: str,
        node_type: Literal["entity", "concept", "document", "user", "event"],
        label: str,
        properties: Optional[MetadataDict] = None,
        embedding: Optional[list[float]] = None,
        source: Optional[str] = None,
    ) -> KnowledgeGraphNode:
        """Add a node to the knowledge graph."""
        if node_id in self.nodes:
            # Update existing node
            existing_node = self.nodes[node_id]
            existing_node["updated_at"] = time.time()
            if properties:
                existing_node["properties"].update(properties)
            if embedding:
                existing_node["embedding"] = embedding
            return existing_node

        new_node: KnowledgeGraphNode = {
            "id": node_id,
            "type": node_type,
            "label": label,
            "properties": properties or {},
            "embedding": embedding,
            "created_at": time.time(),
            "updated_at": time.time(),
            "confidence": 1.0,
            "source": source,
        }

        self.nodes[node_id] = new_node
        self._nodes_created += 1
        self.analytics["nodes_created"] = self._nodes_created
        logger.debug(f"Added node {node_id} of type {node_type}")
        return new_node

    async def add_edge(
        self,
        edge_id: str,
        source_id: str,
        target_id: str,
        relationship_type: Literal[
            "related_to",
            "part_of",
            "instance_of",
            "contains",
            "similar_to",
            "causes",
            "enables",
            "requires",
        ],
        properties: Optional[MetadataDict] = None,
        weight: float = 1.0,
        source: Optional[str] = None,
    ) -> Optional[KnowledgeGraphEdge]:
        """Add an edge to the knowledge graph."""
        if source_id not in self.nodes or target_id not in self.nodes:
            logger.warning(f"Cannot add edge: missing nodes {source_id} or {target_id}")
            return None

        edge: KnowledgeGraphEdge = {
            "id": edge_id,
            "source_id": source_id,
            "target_id": target_id,
            "relationship_type": relationship_type,
            "properties": properties or {},
            "weight": weight,
            "created_at": time.time(),
            "updated_at": time.time(),
            "confidence": 1.0,
            "source": source,
        }

        self.edges[edge_id] = edge
        self._edges_created += 1
        self.analytics["edges_created"] = self._edges_created
        logger.debug(f"Added edge {edge_id} from {source_id} to {target_id}")
        return edge

    async def process_document(
        self,
        document_id: str,
        content: str,
        metadata: Optional[MetadataDict] = None,
    ) -> DocumentProcessingResult:
        """Process a document to extract entities and relationships."""
        start_time = time.time()

        # Create document node
        await self.add_node(
            node_id=document_id,
            node_type="document",
            label=f"Document {document_id}",
            properties={**(metadata or {}), "content_length": len(content)},
        )

        # Extract entities
        entities = await self.entity_extractor.extract_entities(content)

        # Create entity nodes
        entity_nodes = []
        for i, entity in enumerate(entities):
            node_id = f"{document_id}_entity_{i}"

            # Create combined properties dictionary
            combined_properties: MetadataDict = {
                "text": entity["text"],
                "start_pos": entity["start"],
                "end_pos": entity["end"],
                "document_id": document_id,
                "confidence": entity["confidence"],
            }

            # Add any additional metadata properties
            if metadata:
                for key, value in metadata.items():
                    # Ensure value is a valid MetadataValue type
                    if isinstance(value, (str, int, float, bool)) or value is None:
                        combined_properties[key] = value

            node = await self.add_node(
                node_id=node_id,
                node_type="entity",
                label=entity["text"],
                properties=combined_properties,
                source="entity_extractor",
            )
            entity_nodes.append(node)

            # Connect entity to document
            await self.add_edge(
                edge_id=f"{document_id}_contains_{node_id}",
                source_id=document_id,
                target_id=node_id,
                relationship_type="contains",
                weight=entity["confidence"],
                source="entity_extractor",
            )

        # Extract relationships
        relationships = await self.relationship_mapper.extract_relationships(
            content, entities
        )

        # Create relationship edges
        for i, rel in enumerate(relationships):
            source_entity_id = f"{document_id}_entity_{entities.index(rel['source'])}"
            target_entity_id = f"{document_id}_entity_{entities.index(rel['target'])}"

            # Map relationship types to valid literal types
            rel_type = rel["type"]

            def map_relationship_type(
                rel_type: str,
            ) -> Literal[
                "related_to",
                "part_of",
                "instance_of",
                "contains",
                "similar_to",
                "causes",
                "enables",
                "requires",
            ]:
                """Map extracted relationship type to valid literal type."""
                type_mapping: dict[
                    str,
                    Literal[
                        "related_to",
                        "part_of",
                        "instance_of",
                        "contains",
                        "similar_to",
                        "causes",
                        "enables",
                        "requires",
                    ],
                ] = {
                    "contains": "contains",
                    "part_of": "part_of",
                    "similar_to": "similar_to",
                    "causes": "causes",
                    "enables": "enables",
                }
                return type_mapping.get(rel_type, "related_to")

            mapped_type = map_relationship_type(rel_type)

            await self.add_edge(
                edge_id=f"{document_id}_rel_{i}",
                source_id=source_entity_id,
                target_id=target_entity_id,
                relationship_type=mapped_type,
                properties={"context": rel["context"]},
                weight=rel["confidence"],
                source="relationship_mapper",
            )

        processing_time = time.time() - start_time

        return {
            "document_id": document_id,
            "entities_found": len(entities),
            "relationships_found": len(relationships),
            "processing_time": processing_time,
            "success": True,
        }

    async def query_nodes(self, query: KnowledgeGraphQuery) -> list[KnowledgeGraphNode]:
        """Query nodes in the knowledge graph."""
        start_time = time.time()
        results = []

        # Filter by node type
        if "node_types" in query:
            filtered_nodes = [
                node
                for node in self.nodes.values()
                if node["type"] in query["node_types"]
            ]
        else:
            filtered_nodes = list(self.nodes.values())

        # Apply additional filters
        if "filter_conditions" in query:
            filtered_nodes = [
                node
                for node in filtered_nodes
                if self._matches_filter(node, query["filter_conditions"])
            ]

        # Limit results
        max_nodes = query.get("max_nodes", 100)
        results = filtered_nodes[:max_nodes]

        # Update analytics
        query_time = time.time() - start_time
        self._queries_performed += 1
        self.analytics["queries_performed"] = self._queries_performed
        self._update_average_query_time(query_time)

        return results

    async def query_edges(self, query: KnowledgeGraphQuery) -> list[KnowledgeGraphEdge]:
        """Query edges in the knowledge graph."""
        # Filter by relationship type
        if "relationship_types" in query:
            filtered_edges = [
                edge
                for edge in self.edges.values()
                if edge["relationship_type"] in query["relationship_types"]
            ]
        else:
            filtered_edges = list(self.edges.values())

        # Apply additional filters
        if "filter_conditions" in query:
            filtered_edges = [
                edge
                for edge in filtered_edges
                if self._matches_edge_filter(edge, query["filter_conditions"])
            ]

        # Limit results
        max_nodes = query.get("max_nodes", 100)
        return filtered_edges[:max_nodes]

    async def find_related_nodes(
        self,
        node_id: str,
        max_depth: int = 2,
        relationship_types: Optional[list[str]] = None,
    ) -> list[KnowledgeGraphNode]:
        """Find nodes related to a given node."""
        if node_id not in self.nodes:
            return []

        related_nodes = set()
        current_level = {node_id}
        visited = {node_id}

        for _depth in range(max_depth):
            next_level = set()

            for current_node in current_level:
                # Find outgoing edges
                for edge in self.edges.values():
                    if edge["source_id"] == current_node:
                        target_id = edge["target_id"]
                        if target_id not in visited:
                            if (
                                not relationship_types
                                or edge["relationship_type"] in relationship_types
                            ):
                                next_level.add(target_id)
                                related_nodes.add(target_id)
                            visited.add(target_id)

                    # Find incoming edges
                    if edge["target_id"] == current_node:
                        source_id = edge["source_id"]
                        if source_id not in visited:
                            if (
                                not relationship_types
                                or edge["relationship_type"] in relationship_types
                            ):
                                next_level.add(source_id)
                                related_nodes.add(source_id)
                            visited.add(source_id)

            current_level = next_level

        return [
            self.nodes[node_id] for node_id in related_nodes if node_id in self.nodes
        ]

    async def get_node_neighbors(
        self, node_id: str, relationship_types: Optional[list[str]] = None
    ) -> tuple[list[KnowledgeGraphNode], list[KnowledgeGraphEdge]]:
        """Get immediate neighbors of a node."""
        if node_id not in self.nodes:
            return [], []

        neighbors = []
        edges = []

        for edge in self.edges.values():
            neighbor_node = None

            if edge["source_id"] == node_id:
                if edge["target_id"] in self.nodes:
                    neighbor_node = self.nodes[edge["target_id"]]
            elif edge["target_id"] == node_id and edge["source_id"] in self.nodes:
                neighbor_node = self.nodes[edge["source_id"]]

            if neighbor_node and (
                not relationship_types
                or edge["relationship_type"] in relationship_types
            ):
                neighbors.append(neighbor_node)
                edges.append(edge)

        return neighbors, edges

    async def update_node(
        self,
        node_id: str,
        properties: MetadataDict,
        confidence: Optional[float] = None,
    ) -> Optional[KnowledgeGraphNode]:
        """Update a node in the knowledge graph."""
        if node_id not in self.nodes:
            return None

        node = self.nodes[node_id]
        node["properties"].update(properties)
        node["updated_at"] = time.time()
        if confidence is not None:
            node["confidence"] = confidence

        return node

    async def update_edge(
        self,
        edge_id: str,
        properties: MetadataDict,
        weight: Optional[float] = None,
    ) -> Optional[KnowledgeGraphEdge]:
        """Update an edge in the knowledge graph."""
        if edge_id not in self.edges:
            return None

        edge = self.edges[edge_id]
        edge["properties"].update(properties)
        edge["updated_at"] = time.time()
        if weight is not None:
            edge["weight"] = weight

        return edge

    async def delete_node(self, node_id: str) -> bool:
        """Delete a node and its associated edges."""
        if node_id not in self.nodes:
            return False

        # Delete associated edges
        edges_to_delete = [
            edge_id
            for edge_id, edge in self.edges.items()
            if edge["source_id"] == node_id or edge["target_id"] == node_id
        ]

        for edge_id in edges_to_delete:
            del self.edges[edge_id]

        # Delete node
        del self.nodes[node_id]
        return True

    async def delete_edge(self, edge_id: str) -> bool:
        """Delete an edge from the knowledge graph."""
        if edge_id in self.edges:
            del self.edges[edge_id]
            return True
        return False

    def get_metrics(self) -> RAGMetrics:
        """Get knowledge graph metrics."""
        return {
            "total_queries": self._queries_performed,
            "cache_hit_rate": 0.0,  # Not applicable for knowledge graph
            "average_response_time": self._average_query_time,
            "average_relevance_score": 0.0,  # Not applicable for knowledge graph
            "document_count": len(
                [n for n in self.nodes.values() if n["type"] == "document"]
            ),
            "vector_dimension": 0,  # Not applicable for knowledge graph
            "knowledge_graph_nodes": len(self.nodes),
            "knowledge_graph_edges": len(self.edges),
            "context_optimizations": 0,  # Not applicable for knowledge graph
            "error_rate": 0.0,
            "last_updated": time.time(),
        }

    def _matches_filter(
        self, node: KnowledgeGraphNode, filter_conditions: MetadataDict
    ) -> bool:
        """Check if a node matches filter conditions."""
        for key, value in filter_conditions.items():
            if (
                (key == "type" and node["type"] != value)
                or (key in node["properties"] and node["properties"][key] != value)
                or (key not in node["properties"] and key != "type")
            ):
                return False
        return True

    def _matches_edge_filter(
        self, edge: KnowledgeGraphEdge, filter_conditions: MetadataDict
    ) -> bool:
        """Check if an edge matches filter conditions."""
        for key, value in filter_conditions.items():
            if (
                (key == "relationship_type" and edge["relationship_type"] != value)
                or (key == "source_id" and edge["source_id"] != value)
                or (key == "target_id" and edge["target_id"] != value)
                or (key in edge["properties"] and edge["properties"][key] != value)
                or (
                    key not in edge["properties"]
                    and key
                    not in [
                        "relationship_type",
                        "source_id",
                        "target_id",
                    ]
                )
            ):
                return False
        return True

    def _update_average_query_time(self, query_time: float) -> None:
        """Update average query time."""
        if self._queries_performed == 1:
            self._average_query_time = query_time
        else:
            self._average_query_time = (
                self._average_query_time * (self._queries_performed - 1) + query_time
            ) / self._queries_performed

        self.analytics["average_query_time"] = self._average_query_time

    async def export_graph(self) -> GraphExportData:
        """Export the knowledge graph data."""
        return {
            "nodes": list(self.nodes.values()),
            "edges": list(self.edges.values()),
            "metadata": {
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
                "export_timestamp": time.time(),
                "analytics": self.analytics,
            },
        }

    async def import_graph(self, graph_data: GraphExportData) -> GraphImportResult:
        """Import knowledge graph data."""
        imported_nodes = 0
        imported_edges = 0

        # Import nodes
        for node_data in graph_data.get("nodes", []):
            self.nodes[node_data["id"]] = node_data
            imported_nodes += 1

        # Import edges
        for edge_data in graph_data.get("edges", []):
            self.edges[edge_data["id"]] = edge_data
            imported_edges += 1

        return {
            "nodes_imported": imported_nodes,
            "edges_imported": imported_edges,
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
        }
