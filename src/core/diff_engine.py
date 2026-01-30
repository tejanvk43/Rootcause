"""
Diff engine for SystemStateVCS.
Compares snapshots using hash-based object comparison.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from ..storage.object_store import ObjectStore, StateObject
from .snapshot_engine import Snapshot, SnapshotEngine

logger = logging.getLogger(__name__)


@dataclass
class ObjectChange:
    """Represents a change to a single object between snapshots."""
    change_type: str  # "added", "removed", "modified"
    object_type: str  # "file", "service", "port", etc.
    source: str       # identifier (path, name, port)
    old_hash: Optional[str] = None
    new_hash: Optional[str] = None
    old_object: Optional[StateObject] = None
    new_object: Optional[StateObject] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "change_type": self.change_type,
            "object_type": self.object_type,
            "source": self.source,
            "old_hash": self.old_hash,
            "new_hash": self.new_hash,
            "old_data": self.old_object.data if self.old_object else None,
            "new_data": self.new_object.data if self.new_object else None
        }
    
    def summary(self) -> str:
        """One-line summary of the change."""
        if self.change_type == "added":
            return f"+ {self.object_type}:{self.source}"
        elif self.change_type == "removed":
            return f"- {self.object_type}:{self.source}"
        else:
            return f"~ {self.object_type}:{self.source}"


@dataclass
class SnapshotDiff:
    """
    Diff between two snapshots.
    
    Contains:
    - added: objects present in new but not old
    - removed: objects present in old but not new
    - modified: same source, different hash
    """
    old_snapshot_id: Optional[str]
    new_snapshot_id: str
    added: List[ObjectChange] = field(default_factory=list)
    removed: List[ObjectChange] = field(default_factory=list)
    modified: List[ObjectChange] = field(default_factory=list)
    
    @property
    def total_changes(self) -> int:
        """Total number of changes."""
        return len(self.added) + len(self.removed) + len(self.modified)
    
    @property
    def has_changes(self) -> bool:
        """Check if there are any changes."""
        return self.total_changes > 0
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "old_snapshot_id": self.old_snapshot_id,
            "new_snapshot_id": self.new_snapshot_id,
            "added": [c.to_dict() for c in self.added],
            "removed": [c.to_dict() for c in self.removed],
            "modified": [c.to_dict() for c in self.modified],
            "summary": {
                "added": len(self.added),
                "removed": len(self.removed),
                "modified": len(self.modified),
                "total": self.total_changes
            }
        }
    
    def format_summary(self) -> str:
        """Format a human-readable summary."""
        lines = [
            f"Diff: {self.old_snapshot_id[:8] if self.old_snapshot_id else 'EMPTY'} → {self.new_snapshot_id[:8]}",
            f"  {len(self.added)} added, {len(self.removed)} removed, {len(self.modified)} modified",
            ""
        ]
        
        if self.added:
            lines.append("Added:")
            for change in self.added:
                lines.append(f"  {change.summary()}")
        
        if self.removed:
            lines.append("Removed:")
            for change in self.removed:
                lines.append(f"  {change.summary()}")
        
        if self.modified:
            lines.append("Modified:")
            for change in self.modified:
                lines.append(f"  {change.summary()}")
        
        return "\n".join(lines)
    
    def to_embedding_text(self) -> str:
        """
        Generate text suitable for embedding in vector store.
        Used for RAG retrieval of snapshot changes.
        """
        parts = [
            f"Snapshot change from {self.old_snapshot_id[:8] if self.old_snapshot_id else 'initial'} to {self.new_snapshot_id[:8]}."
        ]
        
        if self.added:
            added_items = [f"{c.object_type}:{c.source}" for c in self.added]
            parts.append(f"Added: {', '.join(added_items)}.")
        
        if self.removed:
            removed_items = [f"{c.object_type}:{c.source}" for c in self.removed]
            parts.append(f"Removed: {', '.join(removed_items)}.")
        
        if self.modified:
            modified_items = [f"{c.object_type}:{c.source}" for c in self.modified]
            parts.append(f"Modified: {', '.join(modified_items)}.")
        
        return " ".join(parts)


class DiffEngine:
    """
    Engine for computing diffs between snapshots.
    
    Diff is computed by comparing object hash sets:
    - Same source, same hash = unchanged
    - Same source, different hash = modified
    - Source only in old = removed
    - Source only in new = added
    """
    
    def __init__(self, snapshot_engine: SnapshotEngine, object_store: ObjectStore):
        """
        Initialize the diff engine.
        
        Args:
            snapshot_engine: SnapshotEngine instance
            object_store: ObjectStore instance
        """
        self.snapshot_engine = snapshot_engine
        self.object_store = object_store
    
    def _build_source_map(self, snapshot: Snapshot) -> Dict[Tuple[str, str], str]:
        """
        Build a map of (type, source) -> hash for a snapshot.
        """
        source_map = {}
        
        with self.snapshot_engine._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT object_hash, object_type, object_source
                FROM snapshot_objects
                WHERE snapshot_id = ?
                """,
                (snapshot.snapshot_id,)
            ).fetchall()
            
            for row in rows:
                key = (row["object_type"], row["object_source"])
                source_map[key] = row["object_hash"]
        
        return source_map
    
    def diff(
        self,
        old_snapshot_id: Optional[str],
        new_snapshot_id: str,
        include_objects: bool = False
    ) -> SnapshotDiff:
        """
        Compute diff between two snapshots.
        
        Args:
            old_snapshot_id: Old snapshot ID (None for initial commit)
            new_snapshot_id: New snapshot ID
            include_objects: Whether to include full StateObjects in changes
            
        Returns:
            SnapshotDiff with added, removed, modified
        """
        result = SnapshotDiff(
            old_snapshot_id=old_snapshot_id,
            new_snapshot_id=new_snapshot_id
        )
        
        # Get new snapshot
        new_snapshot = self.snapshot_engine.get_snapshot(new_snapshot_id)
        if not new_snapshot:
            logger.error(f"Snapshot {new_snapshot_id} not found")
            return result
        
        # Build source maps
        new_map = self._build_source_map(new_snapshot)
        
        if old_snapshot_id:
            old_snapshot = self.snapshot_engine.get_snapshot(old_snapshot_id)
            if not old_snapshot:
                logger.error(f"Snapshot {old_snapshot_id} not found")
                return result
            old_map = self._build_source_map(old_snapshot)
        else:
            old_map = {}
        
        old_keys = set(old_map.keys())
        new_keys = set(new_map.keys())
        
        # Find added (in new but not old)
        for key in new_keys - old_keys:
            obj_type, source = key
            new_hash = new_map[key]
            change = ObjectChange(
                change_type="added",
                object_type=obj_type,
                source=source,
                new_hash=new_hash
            )
            if include_objects:
                change.new_object = self.object_store.retrieve(new_hash)
            result.added.append(change)
        
        # Find removed (in old but not new)
        for key in old_keys - new_keys:
            obj_type, source = key
            old_hash = old_map[key]
            change = ObjectChange(
                change_type="removed",
                object_type=obj_type,
                source=source,
                old_hash=old_hash
            )
            if include_objects:
                change.old_object = self.object_store.retrieve(old_hash)
            result.removed.append(change)
        
        # Find modified (same source, different hash)
        for key in old_keys & new_keys:
            old_hash = old_map[key]
            new_hash = new_map[key]
            
            if old_hash != new_hash:
                obj_type, source = key
                change = ObjectChange(
                    change_type="modified",
                    object_type=obj_type,
                    source=source,
                    old_hash=old_hash,
                    new_hash=new_hash
                )
                if include_objects:
                    change.old_object = self.object_store.retrieve(old_hash)
                    change.new_object = self.object_store.retrieve(new_hash)
                result.modified.append(change)
        
        logger.debug(f"Diff computed: {result.total_changes} changes")
        return result
    
    def diff_from_parent(self, snapshot_id: str, include_objects: bool = False) -> SnapshotDiff:
        """
        Compute diff from snapshot's parent.
        
        Args:
            snapshot_id: Snapshot to diff
            include_objects: Whether to include full StateObjects
            
        Returns:
            SnapshotDiff comparing parent to this snapshot
        """
        snapshot = self.snapshot_engine.get_snapshot(snapshot_id)
        if not snapshot:
            logger.error(f"Snapshot {snapshot_id} not found")
            return SnapshotDiff(old_snapshot_id=None, new_snapshot_id=snapshot_id)
        
        return self.diff(snapshot.parent_id, snapshot.snapshot_id, include_objects)
    
    def get_history_diffs(self, limit: int = 10, include_objects: bool = False) -> List[SnapshotDiff]:
        """
        Get diffs for recent snapshots (each compared to its parent).
        
        Args:
            limit: Maximum number of diffs
            include_objects: Whether to include full StateObjects
            
        Returns:
            List of SnapshotDiffs, most recent first
        """
        snapshots = self.snapshot_engine.log(limit=limit)
        diffs = []
        
        for snapshot in snapshots:
            diff = self.diff(snapshot.parent_id, snapshot.snapshot_id, include_objects)
            diffs.append(diff)
        
        return diffs
