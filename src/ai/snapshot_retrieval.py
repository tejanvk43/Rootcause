"""
Snapshot-aware retrieval for SystemStateVCS.
Extends the RAG pipeline to work with versioned snapshots.

This module bridges:
- Snapshot diffs (what changed between commits)
- Commit messages (human context)
- Temporal history (snapshot chain)

LLM context now includes SNAPSHOT CONTEXT, not just raw logs.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..core.snapshot_engine import Snapshot, SnapshotEngine
from ..core.diff_engine import DiffEngine, SnapshotDiff, ObjectChange
from ..storage.object_store import ObjectStore
from ..storage.vector_store import LocalVectorStore
from .embeddings import LocalEmbedder

logger = logging.getLogger(__name__)


class SnapshotContext:
    """
    Snapshot-based context for LLM queries.
    
    Contains:
    - Current HEAD snapshot
    - Recent snapshot history
    - Diffs from recent commits
    - Relevant objects by semantic search
    """
    
    def __init__(
        self,
        head_snapshot: Optional[Snapshot] = None,
        recent_snapshots: List[Snapshot] = None,
        recent_diffs: List[SnapshotDiff] = None,
        relevant_objects: List[Dict[str, Any]] = None,
        query: str = ""
    ):
        self.head_snapshot = head_snapshot
        self.recent_snapshots = recent_snapshots or []
        self.recent_diffs = recent_diffs or []
        self.relevant_objects = relevant_objects or []
        self.query = query
    
    def has_sufficient_context(self) -> bool:
        """Check if we have enough context to answer."""
        return bool(self.head_snapshot or self.recent_diffs or self.relevant_objects)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "head_snapshot": self.head_snapshot.to_dict() if self.head_snapshot else None,
            "recent_snapshots": [s.to_dict() for s in self.recent_snapshots],
            "recent_diffs": [d.to_dict() for d in self.recent_diffs],
            "relevant_objects": self.relevant_objects,
            "query": self.query
        }


class SnapshotRetriever:
    """
    Retriever that works with versioned snapshots.
    
    Responsibilities:
    - Embed snapshot diffs for semantic search
    - Retrieve relevant snapshots by content
    - Build snapshot-aware context for LLM
    """
    
    COLLECTION_NAME = "snapshot_diffs"
    
    def __init__(
        self,
        snapshot_engine: SnapshotEngine,
        diff_engine: DiffEngine,
        object_store: ObjectStore,
        vector_store: LocalVectorStore,
        embedder: LocalEmbedder
    ):
        self.snapshot_engine = snapshot_engine
        self.diff_engine = diff_engine
        self.object_store = object_store
        self.vector_store = vector_store
        self.embedder = embedder
    
    def index_snapshot(self, snapshot: Snapshot) -> None:
        """
        Index a snapshot's diff for semantic search.
        
        Embeds:
        - Commit message
        - Diff summary (added/removed/modified)
        - Object sources affected
        """
        diff = self.diff_engine.diff_from_parent(snapshot.snapshot_id)
        
        # Build embedding text
        text_parts = [
            f"Snapshot {snapshot.snapshot_id[:8]}: {snapshot.message}",
            f"At {snapshot.timestamp}",
            diff.to_embedding_text()
        ]
        
        # Add details for modified objects
        for change in diff.modified[:5]:  # Limit to avoid huge texts
            if change.old_object and change.new_object:
                text_parts.append(
                    f"Changed {change.object_type} {change.source}: "
                    f"{change.old_object.data} → {change.new_object.data}"
                )
        
        text = " ".join(text_parts)
        
        # Generate embedding
        embedding = self.embedder.embed_single(text)
        
        # Store in vector store
        doc_id = f"snapshot:{snapshot.snapshot_id}"
        
        try:
            self.vector_store._collection.add(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[text],
                metadatas=[{
                    "type": "snapshot_diff",
                    "snapshot_id": snapshot.snapshot_id,
                    "parent_id": snapshot.parent_id or "",
                    "timestamp": snapshot.timestamp,
                    "message": snapshot.message[:500],
                    "added": len(diff.added),
                    "removed": len(diff.removed),
                    "modified": len(diff.modified)
                }]
            )
            logger.debug(f"Indexed snapshot {snapshot.snapshot_id[:8]}")
        except Exception as e:
            logger.error(f"Failed to index snapshot: {e}")
    
    def index_all_snapshots(self) -> int:
        """Index all unindexed snapshots."""
        snapshots = self.snapshot_engine.log(limit=1000)
        indexed = 0
        
        for snapshot in snapshots:
            try:
                self.index_snapshot(snapshot)
                indexed += 1
            except Exception as e:
                logger.error(f"Failed to index {snapshot.snapshot_id[:8]}: {e}")
        
        logger.info(f"Indexed {indexed} snapshots")
        return indexed
    
    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        include_history: bool = True,
        history_depth: int = 5
    ) -> SnapshotContext:
        """
        Retrieve snapshot context for a query.
        
        Args:
            query: User's natural language query
            top_k: Number of relevant snapshots to retrieve
            include_history: Whether to include recent history
            history_depth: How many recent snapshots to include
            
        Returns:
            SnapshotContext with all relevant information
        """
        context = SnapshotContext(query=query)
        
        # Get HEAD and recent history
        head_id = self.snapshot_engine.get_head()
        if head_id:
            context.head_snapshot = self.snapshot_engine.get_snapshot(head_id)
            
            if include_history:
                context.recent_snapshots = self.snapshot_engine.log(limit=history_depth)
                context.recent_diffs = self.diff_engine.get_history_diffs(
                    limit=history_depth,
                    include_objects=True
                )
        
        # Semantic search for relevant snapshots
        try:
            query_embedding = self.embedder.embed_single(query)
            
            results = self.vector_store._collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                where={"type": "snapshot_diff"}
            )
            
            if results and results['ids'] and results['ids'][0]:
                for i, doc_id in enumerate(results['ids'][0]):
                    snapshot_id = results['metadatas'][0][i].get('snapshot_id')
                    if snapshot_id:
                        context.relevant_objects.append({
                            "snapshot_id": snapshot_id,
                            "similarity": 1 - (results['distances'][0][i] if results.get('distances') else 0),
                            "document": results['documents'][0][i] if results.get('documents') else "",
                            "metadata": results['metadatas'][0][i]
                        })
                        
        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
        
        return context


def format_snapshot_context_for_llm(
    context: SnapshotContext,
    max_diffs: int = 5
) -> str:
    """
    Format snapshot context for LLM consumption.
    
    Args:
        context: SnapshotContext with all retrieved information
        max_diffs: Maximum number of diffs to include
        
    Returns:
        Formatted string for LLM prompt
    """
    lines = []
    
    # Check if we have enough context
    if not context.has_sufficient_context():
        return "I don't have enough system history to answer this question. No snapshots have been created yet."
    
    # Current state (HEAD)
    if context.head_snapshot:
        lines.append("## Current System State (HEAD)")
        lines.append(f"- **Snapshot**: `{context.head_snapshot.snapshot_id[:8]}`")
        lines.append(f"- **Timestamp**: {context.head_snapshot.timestamp}")
        lines.append(f"- **Message**: {context.head_snapshot.message}")
        lines.append(f"- **Objects**: {len(context.head_snapshot.object_hashes)} tracked")
        lines.append("")
    
    # Recent changes (diffs)
    if context.recent_diffs:
        lines.append("## Recent System Changes")
        lines.append("")
        
        for i, diff in enumerate(context.recent_diffs[:max_diffs], 1):
            if not diff.has_changes:
                continue
                
            lines.append(f"### Change {i}")
            lines.append(f"- **Snapshot**: `{diff.new_snapshot_id[:8]}`")
            
            # Get snapshot message
            for snap in context.recent_snapshots:
                if snap.snapshot_id == diff.new_snapshot_id:
                    lines.append(f"- **Message**: {snap.message}")
                    lines.append(f"- **Time**: {snap.timestamp}")
                    break
            
            lines.append(f"- **Added**: {len(diff.added)} objects")
            lines.append(f"- **Removed**: {len(diff.removed)} objects")
            lines.append(f"- **Modified**: {len(diff.modified)} objects")
            
            # Details
            if diff.added:
                lines.append("\n  Added:")
                for change in diff.added[:3]:
                    lines.append(f"    + {change.object_type}:{change.source}")
            
            if diff.removed:
                lines.append("\n  Removed:")
                for change in diff.removed[:3]:
                    lines.append(f"    - {change.object_type}:{change.source}")
            
            if diff.modified:
                lines.append("\n  Modified:")
                for change in diff.modified[:3]:
                    lines.append(f"    ~ {change.object_type}:{change.source}")
                    if change.old_object and change.new_object:
                        # Show what changed
                        old_data = change.old_object.data
                        new_data = change.new_object.data
                        for key in set(old_data.keys()) | set(new_data.keys()):
                            if old_data.get(key) != new_data.get(key):
                                lines.append(f"      {key}: {old_data.get(key)} → {new_data.get(key)}")
            
            lines.append("")
    
    # Semantically relevant snapshots
    if context.relevant_objects:
        lines.append("## Related Snapshots (by semantic similarity)")
        lines.append("")
        
        for obj in context.relevant_objects[:3]:
            similarity = obj.get('similarity', 0)
            lines.append(f"- **{obj['metadata'].get('message', 'Unknown')[:50]}**")
            lines.append(f"  Similarity: {similarity:.2%}")
            lines.append(f"  Snapshot: `{obj['snapshot_id'][:8]}`")
            lines.append(f"  Changes: +{obj['metadata'].get('added', 0)} -{obj['metadata'].get('removed', 0)} ~{obj['metadata'].get('modified', 0)}")
            lines.append("")
    
    # Summary
    lines.append("## Context Summary")
    lines.append(f"- Total snapshots in history: {len(context.recent_snapshots)}")
    lines.append(f"- Relevant snapshots found: {len(context.relevant_objects)}")
    lines.append(f"- Query: \"{context.query}\"")
    
    return "\n".join(lines)


def build_snapshot_aware_prompt(
    query: str,
    context: SnapshotContext,
    system_state: Optional[Dict[str, Any]] = None
) -> str:
    """
    Build a complete prompt with snapshot context.
    
    Args:
        query: User's question
        context: Retrieved snapshot context
        system_state: Optional current live system state
        
    Returns:
        Complete prompt for LLM
    """
    parts = []
    
    # System instruction
    parts.append("""You are SystemStateVCS, an AI assistant that helps troubleshoot infrastructure issues.
You have access to a versioned history of system state snapshots (like Git for infrastructure).
Use the snapshot history and diffs to understand what changed and when.
If you don't have enough information, say so clearly.""")
    parts.append("")
    
    # Snapshot context
    parts.append(format_snapshot_context_for_llm(context))
    parts.append("")
    
    # Live system state if available
    if system_state:
        parts.append("## Live System State")
        parts.append(f"- Hostname: {system_state.get('hostname', 'Unknown')}")
        parts.append(f"- Timestamp: {system_state.get('timestamp', 'Unknown')}")
        
        if 'listening_ports' in system_state:
            ports = system_state['listening_ports'][:10]
            parts.append(f"- Listening ports: {', '.join(map(str, ports))}")
        
        if 'services_running' in system_state:
            parts.append(f"- Running processes: {system_state['services_running']}")
        parts.append("")
    
    # User query
    parts.append("## User Question")
    parts.append(query)
    parts.append("")
    parts.append("Please analyze the system state history and provide your answer:")
    
    return "\n".join(parts)
