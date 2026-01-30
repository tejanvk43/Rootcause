"""
Retrieval module for SystemStateRAG.
Retrieves relevant changes using semantic search and temporal context.
"""

import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime

from .embeddings import LocalEmbedder
from ..storage.vector_store import LocalVectorStore
from ..storage.database import Database
from ..monitors.base_monitor import ChangeEvent

logger = logging.getLogger(__name__)


class RetrievalResult:
    """Container for retrieval results with metadata."""
    
    def __init__(
        self,
        query: str,
        relevant_changes: List[Dict[str, Any]],
        temporal_context: Dict[str, List[ChangeEvent]],
        total_in_db: int
    ):
        self.query = query
        self.relevant_changes = relevant_changes
        self.temporal_context = temporal_context
        self.total_in_db = total_in_db
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'query': self.query,
            'relevant_changes': self.relevant_changes,
            'temporal_context': {
                'before': [c.to_dict() for c in self.temporal_context.get('before', [])],
                'after': [c.to_dict() for c in self.temporal_context.get('after', [])],
            },
            'total_in_db': self.total_in_db,
        }


def retrieve_relevant_changes(
    query: str,
    vector_store: LocalVectorStore,
    database: Database,
    embedder: LocalEmbedder,
    top_k: int = 5,
    include_temporal_context: bool = True,
    temporal_window_minutes: int = 30,
    category: Optional[str] = None,
    component: Optional[str] = None,
) -> RetrievalResult:
    """
    Retrieve changes relevant to a user query.
    
    Uses semantic search to find relevant changes and optionally
    includes temporal context (changes before/after the relevant ones).
    
    Args:
        query: User's natural language query
        vector_store: Vector store for semantic search
        database: Database for structured queries
        embedder: Embedder for query embedding
        top_k: Number of results to retrieve
        include_temporal_context: Whether to include changes around relevant ones
        temporal_window_minutes: Minutes before/after for temporal context
        category: Optional category filter
        component: Optional component filter
        
    Returns:
        RetrievalResult with relevant changes and context
    """
    logger.info(f"Retrieving changes for query: {query[:100]}...")
    
    # Embed the query
    query_embedding = embedder.embed_single(query)
    
    # Search vector store
    search_results = vector_store.search(
        query=query,
        query_embedding=query_embedding,
        top_k=top_k,
        category=category,
        component=component,
    )
    
    # Get temporal context for top results
    temporal_context: Dict[str, List[ChangeEvent]] = {'before': [], 'after': []}
    
    if include_temporal_context and search_results:
        # Get context around the most relevant result
        top_result = search_results[0]
        timestamp = top_result['metadata'].get('timestamp')
        
        if timestamp:
            context = database.get_changes_around(
                timestamp=timestamp,
                window_minutes=temporal_window_minutes,
                limit=5
            )
            temporal_context = context
    
    # Enrich results with full change details from database
    enriched_results = []
    for result in search_results:
        enriched = {
            'id': result['id'],
            'similarity': result['similarity'],
            'document': result['document'],
            'metadata': result['metadata'],
        }
        
        # Try to get full change from database
        db_id = result['metadata'].get('db_id')
        if db_id:
            full_change = database.get_change_by_id(db_id)
            if full_change:
                enriched['full_change'] = full_change.to_dict()
        
        enriched_results.append(enriched)
    
    # Get total count
    stats = database.get_stats()
    total_in_db = stats.get('total_changes', 0)
    
    logger.info(f"Found {len(enriched_results)} relevant changes")
    
    return RetrievalResult(
        query=query,
        relevant_changes=enriched_results,
        temporal_context=temporal_context,
        total_in_db=total_in_db,
    )


def format_changes_for_llm(
    relevant_changes: List[Dict[str, Any]],
    temporal_context: Optional[Dict[str, List[ChangeEvent]]] = None,
    max_changes: int = 10,
) -> str:
    """
    Format retrieved changes for LLM context.
    
    Args:
        relevant_changes: List of relevant change results
        temporal_context: Optional temporal context
        max_changes: Maximum number of changes to include
        
    Returns:
        Formatted string for LLM prompt
    """
    lines = []
    
    # Add relevant changes
    lines.append("## Relevant System Changes (by similarity)")
    lines.append("")
    
    for i, change in enumerate(relevant_changes[:max_changes], 1):
        metadata = change.get('metadata', {})
        similarity = change.get('similarity', 0)
        
        lines.append(f"### Change {i} (Similarity: {similarity:.2%})")
        lines.append(f"- **Timestamp**: {metadata.get('timestamp', 'Unknown')}")
        lines.append(f"- **Component**: {metadata.get('component', 'Unknown')}")
        lines.append(f"- **Category**: {metadata.get('category', 'Unknown')}")
        lines.append(f"- **Type**: {metadata.get('change_type', 'Unknown')}")
        lines.append(f"- **Severity**: {metadata.get('severity', 'info')}")
        
        # Add document text
        doc = change.get('document', '')
        if doc:
            lines.append(f"- **Details**: {doc}")
        
        lines.append("")
    
    # Add temporal context if available
    if temporal_context:
        before = temporal_context.get('before', [])
        after = temporal_context.get('after', [])
        
        if before or after:
            lines.append("## Temporal Context")
            lines.append("")
        
        if before:
            lines.append("### Changes Shortly Before:")
            for change in before[:5]:
                lines.append(f"- [{change.timestamp}] {change.component}: {change.change_type}")
            lines.append("")
        
        if after:
            lines.append("### Changes Shortly After:")
            for change in after[:5]:
                lines.append(f"- [{change.timestamp}] {change.component}: {change.change_type}")
            lines.append("")
    
    return "\n".join(lines)


def build_search_context(
    query: str,
    retrieval_result: RetrievalResult,
    current_state: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Build complete context for LLM from retrieval results.
    
    Args:
        query: Original user query
        retrieval_result: Results from retrieve_relevant_changes
        current_state: Optional current system state
        
    Returns:
        Complete context string for LLM
    """
    sections = []
    
    # Current state if available
    if current_state:
        sections.append("## Current System State")
        sections.append(f"- Platform: {current_state.get('platform', 'Unknown')}")
        sections.append(f"- Timestamp: {current_state.get('timestamp', 'Unknown')}")
        
        # Services
        services = current_state.get('services', {})
        if services:
            sections.append("\n### Active Services:")
            important_services = ['nginx', 'apache', 'mysql', 'postgres', 'redis']
            for svc in important_services:
                if svc in services:
                    sections.append(f"- {svc}: {services[svc]}")
        
        # Ports
        ports = current_state.get('ports', [])
        if ports:
            sections.append("\n### Open Ports:")
            for p in ports[:10]:
                sections.append(f"- Port {p.get('port')}: {p.get('address', '')}")
        
        sections.append("")
    
    # Retrieved changes
    changes_text = format_changes_for_llm(
        retrieval_result.relevant_changes,
        retrieval_result.temporal_context
    )
    sections.append(changes_text)
    
    # Summary
    sections.append("## Summary")
    sections.append(f"- Total changes in database: {retrieval_result.total_in_db}")
    sections.append(f"- Relevant changes found: {len(retrieval_result.relevant_changes)}")
    
    return "\n".join(sections)


if __name__ == "__main__":
    # Test retrieval (requires initialized components)
    logging.basicConfig(level=logging.DEBUG)
    
    print("Retrieval module loaded successfully")
    print("Use retrieve_relevant_changes() with vector_store, database, and embedder")
