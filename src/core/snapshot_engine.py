"""
Snapshot engine for SystemStateVCS.
Manages immutable snapshots that form a linear DAG of system state.
"""

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from contextlib import contextmanager

from ..storage.object_store import ObjectStore, StateObject

logger = logging.getLogger(__name__)


@dataclass
class Snapshot:
    """
    Immutable snapshot of system state.
    
    A snapshot is like a Git commit:
    - Has a unique ID derived from its content
    - References a parent snapshot (except root)
    - Contains a set of object hashes
    - Is immutable once created
    """
    snapshot_id: str
    parent_id: Optional[str]
    timestamp: str
    message: str
    object_hashes: List[str]
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def compute_id(
        cls,
        parent_id: Optional[str],
        object_hashes: List[str],
        timestamp: str,
        message: str
    ) -> str:
        """
        Compute snapshot ID from content.
        ID = SHA256(parent_id + sorted(object_hashes) + timestamp + message)
        """
        content = {
            "parent_id": parent_id or "",
            "object_hashes": sorted(object_hashes),
            "timestamp": timestamp,
            "message": message
        }
        canonical = json.dumps(content, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(canonical.encode('utf-8')).hexdigest()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "snapshot_id": self.snapshot_id,
            "parent_id": self.parent_id,
            "timestamp": self.timestamp,
            "message": self.message,
            "object_hashes": self.object_hashes,
            "metadata": self.metadata
        }
    
    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> 'Snapshot':
        """Create from dictionary."""
        return cls(
            snapshot_id=d["snapshot_id"],
            parent_id=d.get("parent_id"),
            timestamp=d["timestamp"],
            message=d["message"],
            object_hashes=d["object_hashes"],
            metadata=d.get("metadata", {})
        )
    
    def __repr__(self):
        parent = self.parent_id[:8] if self.parent_id else "ROOT"
        return f"Snapshot({self.snapshot_id[:8]}←{parent}: {self.message[:30]})"


class SnapshotEngine:
    """
    Engine for creating and managing snapshots.
    
    Responsibilities:
    - Create new snapshots from current system state
    - Store snapshot metadata in SQLite
    - Maintain snapshot chain (linear DAG)
    - Retrieve snapshots by ID or range
    """
    
    SCHEMA = """
    -- Snapshot metadata
    CREATE TABLE IF NOT EXISTS snapshots (
        snapshot_id TEXT PRIMARY KEY,
        parent_id TEXT,
        timestamp TEXT NOT NULL,
        message TEXT NOT NULL,
        object_count INTEGER NOT NULL,
        metadata TEXT DEFAULT '{}',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (parent_id) REFERENCES snapshots(snapshot_id)
    );
    
    CREATE INDEX IF NOT EXISTS idx_snapshots_timestamp ON snapshots(timestamp);
    CREATE INDEX IF NOT EXISTS idx_snapshots_parent ON snapshots(parent_id);
    
    -- Object references per snapshot
    CREATE TABLE IF NOT EXISTS snapshot_objects (
        snapshot_id TEXT NOT NULL,
        object_hash TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_source TEXT NOT NULL,
        PRIMARY KEY (snapshot_id, object_hash),
        FOREIGN KEY (snapshot_id) REFERENCES snapshots(snapshot_id)
    );
    
    CREATE INDEX IF NOT EXISTS idx_snapshot_objects_hash ON snapshot_objects(object_hash);
    CREATE INDEX IF NOT EXISTS idx_snapshot_objects_type ON snapshot_objects(object_type);
    
    -- HEAD pointer (current snapshot)
    CREATE TABLE IF NOT EXISTS refs (
        name TEXT PRIMARY KEY,
        snapshot_id TEXT,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (snapshot_id) REFERENCES snapshots(snapshot_id)
    );
    """
    
    def __init__(self, db_path: Path | str, object_store: ObjectStore):
        """
        Initialize the snapshot engine.
        
        Args:
            db_path: Path to SQLite database
            object_store: ObjectStore for storing state objects
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.object_store = object_store
        
        self._init_db()
        logger.info(f"SnapshotEngine initialized: {self.db_path}")
    
    def _init_db(self) -> None:
        """Initialize database schema."""
        with self._get_connection() as conn:
            conn.executescript(self.SCHEMA)
            conn.commit()
    
    @contextmanager
    def _get_connection(self):
        """Get database connection."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def get_head(self) -> Optional[str]:
        """Get current HEAD snapshot ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT snapshot_id FROM refs WHERE name = 'HEAD'"
            ).fetchone()
            return row["snapshot_id"] if row else None
    
    def _set_head(self, conn, snapshot_id: str) -> None:
        """Update HEAD reference."""
        conn.execute(
            """
            INSERT OR REPLACE INTO refs (name, snapshot_id, updated_at)
            VALUES ('HEAD', ?, ?)
            """,
            (snapshot_id, datetime.now().isoformat())
        )
    
    def commit(
        self,
        objects: List[StateObject],
        message: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Snapshot:
        """
        Create a new snapshot from objects.
        
        Args:
            objects: List of StateObjects representing current state
            message: Commit message
            metadata: Optional additional metadata
            
        Returns:
            New Snapshot
        """
        # Store all objects
        object_hashes = self.object_store.store_batch(objects)
        
        # Get parent
        parent_id = self.get_head()
        
        # Create timestamp
        timestamp = datetime.now().isoformat()
        
        # Compute snapshot ID
        snapshot_id = Snapshot.compute_id(parent_id, object_hashes, timestamp, message)
        
        # Create snapshot
        snapshot = Snapshot(
            snapshot_id=snapshot_id,
            parent_id=parent_id,
            timestamp=timestamp,
            message=message,
            object_hashes=object_hashes,
            metadata=metadata or {}
        )
        
        # Store in database
        with self._get_connection() as conn:
            # Insert snapshot
            conn.execute(
                """
                INSERT INTO snapshots (snapshot_id, parent_id, timestamp, message, object_count, metadata)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.snapshot_id,
                    snapshot.parent_id,
                    snapshot.timestamp,
                    snapshot.message,
                    len(object_hashes),
                    json.dumps(snapshot.metadata)
                )
            )
            
            # Insert object references
            for obj, obj_hash in zip(objects, object_hashes):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO snapshot_objects (snapshot_id, object_hash, object_type, object_source)
                    VALUES (?, ?, ?, ?)
                    """,
                    (snapshot.snapshot_id, obj_hash, obj.type, obj.source)
                )
            
            # Update HEAD
            self._set_head(conn, snapshot.snapshot_id)
            conn.commit()
        
        logger.info(f"Created snapshot {snapshot.snapshot_id[:8]}: {message}")
        return snapshot
    
    def get_snapshot(self, snapshot_id: str) -> Optional[Snapshot]:
        """
        Retrieve a snapshot by ID.
        
        Args:
            snapshot_id: Full or partial snapshot ID
            
        Returns:
            Snapshot or None
        """
        with self._get_connection() as conn:
            # Support partial IDs
            row = conn.execute(
                """
                SELECT snapshot_id, parent_id, timestamp, message, metadata
                FROM snapshots
                WHERE snapshot_id LIKE ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                (snapshot_id + '%',)
            ).fetchone()
            
            if not row:
                return None
            
            # Get object hashes
            objects = conn.execute(
                "SELECT object_hash FROM snapshot_objects WHERE snapshot_id = ?",
                (row["snapshot_id"],)
            ).fetchall()
            
            return Snapshot(
                snapshot_id=row["snapshot_id"],
                parent_id=row["parent_id"],
                timestamp=row["timestamp"],
                message=row["message"],
                object_hashes=[o["object_hash"] for o in objects],
                metadata=json.loads(row["metadata"] or '{}')
            )
    
    def get_snapshot_objects(self, snapshot_id: str) -> List[StateObject]:
        """
        Get all objects in a snapshot.
        
        Args:
            snapshot_id: Snapshot ID
            
        Returns:
            List of StateObjects
        """
        snapshot = self.get_snapshot(snapshot_id)
        if not snapshot:
            return []
        
        objects = []
        for obj_hash in snapshot.object_hashes:
            obj = self.object_store.retrieve(obj_hash)
            if obj:
                objects.append(obj)
        return objects
    
    def log(self, limit: int = 20) -> List[Snapshot]:
        """
        Get snapshot history (most recent first).
        
        Args:
            limit: Maximum number of snapshots to return
            
        Returns:
            List of Snapshots
        """
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT snapshot_id, parent_id, timestamp, message, metadata
                FROM snapshots
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()
            
            snapshots = []
            for row in rows:
                objects = conn.execute(
                    "SELECT object_hash FROM snapshot_objects WHERE snapshot_id = ?",
                    (row["snapshot_id"],)
                ).fetchall()
                
                snapshots.append(Snapshot(
                    snapshot_id=row["snapshot_id"],
                    parent_id=row["parent_id"],
                    timestamp=row["timestamp"],
                    message=row["message"],
                    object_hashes=[o["object_hash"] for o in objects],
                    metadata=json.loads(row["metadata"] or '{}')
                ))
            
            return snapshots
    
    def get_ancestry(self, snapshot_id: str, depth: int = 10) -> List[Snapshot]:
        """
        Get snapshot ancestry chain.
        
        Args:
            snapshot_id: Starting snapshot
            depth: Maximum ancestors to return
            
        Returns:
            List of Snapshots from newest to oldest
        """
        snapshots = []
        current_id = snapshot_id
        
        for _ in range(depth):
            snapshot = self.get_snapshot(current_id)
            if not snapshot:
                break
            snapshots.append(snapshot)
            if not snapshot.parent_id:
                break
            current_id = snapshot.parent_id
        
        return snapshots
    
    def get_all_referenced_hashes(self) -> Set[str]:
        """Get all object hashes referenced by any snapshot."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT object_hash FROM snapshot_objects"
            ).fetchall()
            return {row["object_hash"] for row in rows}
    
    def count_snapshots(self) -> int:
        """Count total snapshots."""
        with self._get_connection() as conn:
            row = conn.execute("SELECT COUNT(*) as cnt FROM snapshots").fetchone()
            return row["cnt"]
