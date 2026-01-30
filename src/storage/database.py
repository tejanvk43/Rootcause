"""
SQLite database for storing system change logs.
Provides structured storage and querying for ChangeEvents.
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from contextlib import contextmanager

from ..monitors.base_monitor import ChangeEvent

logger = logging.getLogger(__name__)


class Database:
    """
    SQLite database for storing system changes.
    
    Provides persistent storage for ChangeEvents with
    support for filtering, pagination, and indexing tracking.
    """
    
    # SQL schema for the changes table
    SCHEMA = """
    CREATE TABLE IF NOT EXISTS changes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL,
        platform TEXT NOT NULL,
        category TEXT NOT NULL,
        component TEXT NOT NULL,
        change_type TEXT NOT NULL,
        details TEXT NOT NULL,
        severity TEXT DEFAULT 'info',
        indexed INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE INDEX IF NOT EXISTS idx_changes_timestamp ON changes(timestamp);
    CREATE INDEX IF NOT EXISTS idx_changes_category ON changes(category);
    CREATE INDEX IF NOT EXISTS idx_changes_component ON changes(component);
    CREATE INDEX IF NOT EXISTS idx_changes_indexed ON changes(indexed);
    CREATE INDEX IF NOT EXISTS idx_changes_severity ON changes(severity);
    
    CREATE TABLE IF NOT EXISTS metadata (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE TABLE IF NOT EXISTS chat_sessions (
        id TEXT PRIMARY KEY,
        title TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        sources TEXT,
        confidence REAL DEFAULT 0.0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (session_id) REFERENCES chat_sessions(id)
    );
    
    CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);
    CREATE INDEX IF NOT EXISTS idx_chat_messages_created ON chat_messages(created_at);
    """
    
    def __init__(self, db_path: Path | str):
        """
        Initialize the database connection.
        
        Args:
            db_path: Path to the SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self._init_db()
        logger.info(f"Database initialized: {self.db_path}")
    
    def _init_db(self) -> None:
        """Initialize the database schema."""
        with self._get_connection() as conn:
            conn.executescript(self.SCHEMA)
            conn.commit()
    
    @contextmanager
    def _get_connection(self):
        """Get a database connection with proper cleanup."""
        conn = sqlite3.connect(
            str(self.db_path),
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def insert_change(self, change: ChangeEvent) -> int:
        """
        Insert a change event into the database.
        
        Args:
            change: The ChangeEvent to insert
            
        Returns:
            The ID of the inserted row
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO changes (timestamp, platform, category, component, 
                                   change_type, details, severity, indexed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    change.timestamp,
                    change.platform,
                    change.category,
                    change.component,
                    change.change_type,
                    json.dumps(change.details),
                    change.severity,
                    1 if change.indexed else 0
                )
            )
            conn.commit()
            return cursor.lastrowid
    
    def insert_changes(self, changes: List[ChangeEvent]) -> List[int]:
        """
        Insert multiple changes in a single transaction.
        
        Args:
            changes: List of ChangeEvents to insert
            
        Returns:
            List of inserted row IDs
        """
        if not changes:
            return []
        
        ids = []
        with self._get_connection() as conn:
            for change in changes:
                cursor = conn.execute(
                    """
                    INSERT INTO changes (timestamp, platform, category, component, 
                                       change_type, details, severity, indexed)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        change.timestamp,
                        change.platform,
                        change.category,
                        change.component,
                        change.change_type,
                        json.dumps(change.details),
                        change.severity,
                        1 if change.indexed else 0
                    )
                )
                ids.append(cursor.lastrowid)
            conn.commit()
        
        logger.debug(f"Inserted {len(ids)} changes")
        return ids
    
    def get_changes(
        self,
        category: Optional[str] = None,
        component: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        severity: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[ChangeEvent]:
        """
        Query changes with optional filters.
        
        Args:
            category: Filter by category (file, service, etc.)
            component: Filter by component name
            since: Filter changes after this timestamp (ISO format)
            until: Filter changes before this timestamp (ISO format)
            severity: Filter by severity level
            limit: Maximum number of results
            offset: Offset for pagination
            
        Returns:
            List of ChangeEvent objects
        """
        query = "SELECT * FROM changes WHERE 1=1"
        params = []
        
        if category:
            query += " AND category = ?"
            params.append(category)
        
        if component:
            query += " AND component LIKE ?"
            params.append(f"%{component}%")
        
        if since:
            query += " AND timestamp >= ?"
            params.append(since)
        
        if until:
            query += " AND timestamp <= ?"
            params.append(until)
        
        if severity:
            query += " AND severity = ?"
            params.append(severity)
        
        query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        with self._get_connection() as conn:
            rows = conn.execute(query, params).fetchall()
        
        return [self._row_to_change(row) for row in rows]
    
    def get_change_by_id(self, change_id: int) -> Optional[ChangeEvent]:
        """Get a single change by ID."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM changes WHERE id = ?",
                (change_id,)
            ).fetchone()
        
        return self._row_to_change(row) if row else None
    
    def get_unindexed_changes(self, limit: int = 100) -> List[ChangeEvent]:
        """
        Get changes that haven't been indexed for vector search.
        
        Args:
            limit: Maximum number of results
            
        Returns:
            List of unindexed ChangeEvent objects
        """
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM changes 
                WHERE indexed = 0 
                ORDER BY timestamp ASC 
                LIMIT ?
                """,
                (limit,)
            ).fetchall()
        
        return [self._row_to_change(row) for row in rows]
    
    def mark_indexed(self, change_ids: List[int]) -> None:
        """
        Mark changes as indexed.
        
        Args:
            change_ids: List of change IDs to mark as indexed
        """
        if not change_ids:
            return
        
        placeholders = ','.join(['?' for _ in change_ids])
        
        with self._get_connection() as conn:
            conn.execute(
                f"UPDATE changes SET indexed = 1 WHERE id IN ({placeholders})",
                change_ids
            )
            conn.commit()
        
        logger.debug(f"Marked {len(change_ids)} changes as indexed")
    
    def get_changes_around(
        self,
        timestamp: str,
        window_minutes: int = 30,
        limit: int = 10
    ) -> Dict[str, List[ChangeEvent]]:
        """
        Get changes around a specific timestamp.
        
        Args:
            timestamp: Center timestamp (ISO format)
            window_minutes: Minutes before and after to search
            limit: Maximum changes in each direction
            
        Returns:
            Dictionary with 'before' and 'after' lists
        """
        try:
            center = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        except ValueError:
            center = datetime.now()
        
        before_time = (center - timedelta(minutes=window_minutes)).isoformat()
        after_time = (center + timedelta(minutes=window_minutes)).isoformat()
        
        with self._get_connection() as conn:
            # Changes before
            before_rows = conn.execute(
                """
                SELECT * FROM changes 
                WHERE timestamp < ? AND timestamp >= ?
                ORDER BY timestamp DESC 
                LIMIT ?
                """,
                (timestamp, before_time, limit)
            ).fetchall()
            
            # Changes after
            after_rows = conn.execute(
                """
                SELECT * FROM changes 
                WHERE timestamp > ? AND timestamp <= ?
                ORDER BY timestamp ASC 
                LIMIT ?
                """,
                (timestamp, after_time, limit)
            ).fetchall()
        
        return {
            'before': [self._row_to_change(row) for row in before_rows],
            'after': [self._row_to_change(row) for row in after_rows],
        }
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with counts and aggregations
        """
        with self._get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0]
            indexed = conn.execute("SELECT COUNT(*) FROM changes WHERE indexed = 1").fetchone()[0]
            
            by_category = dict(conn.execute(
                "SELECT category, COUNT(*) FROM changes GROUP BY category"
            ).fetchall())
            
            by_severity = dict(conn.execute(
                "SELECT severity, COUNT(*) FROM changes GROUP BY severity"
            ).fetchall())
            
            # Recent changes (last 24 hours)
            yesterday = (datetime.now() - timedelta(hours=24)).isoformat()
            recent = conn.execute(
                "SELECT COUNT(*) FROM changes WHERE timestamp > ?",
                (yesterday,)
            ).fetchone()[0]
        
        return {
            'total_changes': total,
            'indexed_changes': indexed,
            'unindexed_changes': total - indexed,
            'by_category': by_category,
            'by_severity': by_severity,
            'changes_last_24h': recent,
        }
    
    def get_metadata(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Get a metadata value."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT value FROM metadata WHERE key = ?",
                (key,)
            ).fetchone()
        
        return row[0] if row else default
    
    def set_metadata(self, key: str, value: str) -> None:
        """Set a metadata value."""
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO metadata (key, value, updated_at)
                VALUES (?, ?, ?)
                """,
                (key, value, datetime.now().isoformat())
            )
            conn.commit()
    
    def clear_all(self) -> None:
        """Clear all data from the database (use with caution!)."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM changes")
            conn.execute("DELETE FROM metadata")
            conn.commit()
        logger.warning("Database cleared")
    
    def _row_to_change(self, row: sqlite3.Row) -> ChangeEvent:
        """Convert a database row to a ChangeEvent."""
        return ChangeEvent(
            id=row['id'],
            timestamp=row['timestamp'],
            platform=row['platform'],
            category=row['category'],
            component=row['component'],
            change_type=row['change_type'],
            details=json.loads(row['details']),
            severity=row['severity'],
            indexed=bool(row['indexed'])
        )
    
    def close(self) -> None:
        """Close the database (no-op for SQLite with context managers)."""
        pass


def init_db(db_path: Path | str) -> Database:
    """
    Initialize and return a Database instance.
    
    Args:
        db_path: Path to the SQLite database file
        
    Returns:
        Configured Database instance
    """
    return Database(db_path)


# ============================================================================
# Chat History Methods
# ============================================================================

import uuid

class ChatHistory:
    """Manages chat session history in the database."""
    
    def __init__(self, database: Database):
        self.db = database
    
    def create_session(self, title: Optional[str] = None) -> str:
        """Create a new chat session."""
        session_id = str(uuid.uuid4())[:8]
        now = datetime.now().isoformat()
        
        with self.db._get_connection() as conn:
            conn.execute(
                "INSERT INTO chat_sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, title or f"Chat {session_id}", now, now)
            )
            conn.commit()
        
        return session_id
    
    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        sources: Optional[List[Dict]] = None,
        confidence: float = 0.0
    ) -> int:
        """Add a message to a chat session."""
        now = datetime.now().isoformat()
        sources_json = json.dumps(sources) if sources else None
        
        with self.db._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO chat_messages (session_id, role, content, sources, confidence, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (session_id, role, content, sources_json, confidence, now)
            )
            # Update session timestamp
            conn.execute(
                "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
                (now, session_id)
            )
            conn.commit()
            return cursor.lastrowid
    
    def get_session_messages(self, session_id: str, limit: int = 50) -> List[Dict]:
        """Get all messages for a session."""
        with self.db._get_connection() as conn:
            cursor = conn.execute(
                """SELECT id, role, content, sources, confidence, created_at
                   FROM chat_messages WHERE session_id = ?
                   ORDER BY created_at ASC LIMIT ?""",
                (session_id, limit)
            )
            rows = cursor.fetchall()
            
        return [
            {
                'id': row[0],
                'role': row[1],
                'content': row[2],
                'sources': json.loads(row[3]) if row[3] else [],
                'confidence': row[4],
                'created_at': row[5]
            }
            for row in rows
        ]
    
    def get_sessions(self, limit: int = 20) -> List[Dict]:
        """Get recent chat sessions."""
        with self.db._get_connection() as conn:
            cursor = conn.execute(
                """SELECT id, title, created_at, updated_at
                   FROM chat_sessions ORDER BY updated_at DESC LIMIT ?""",
                (limit,)
            )
            rows = cursor.fetchall()
        
        return [
            {
                'id': row[0],
                'title': row[1],
                'created_at': row[2],
                'updated_at': row[3]
            }
            for row in rows
        ]
    
    def update_session_title(self, session_id: str, title: str) -> None:
        """Update the title of a chat session."""
        with self.db._get_connection() as conn:
            conn.execute(
                "UPDATE chat_sessions SET title = ? WHERE id = ?",
                (title, session_id)
            )
            conn.commit()
    
    def delete_session(self, session_id: str) -> None:
        """Delete a chat session and its messages."""
        with self.db._get_connection() as conn:
            conn.execute("DELETE FROM chat_messages WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))
            conn.commit()


if __name__ == "__main__":
    # Test database
    import tempfile
    
    logging.basicConfig(level=logging.DEBUG)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        db = Database(db_path)
        
        # Insert some test changes
        change1 = ChangeEvent.create(
            category="service",
            component="nginx",
            change_type="stopped",
            details={"reason": "manual stop"},
            severity="warning"
        )
        
        change2 = ChangeEvent.create(
            category="file",
            component="nginx",
            change_type="modified",
            details={"file": "/etc/nginx/nginx.conf"}
        )
        
        ids = db.insert_changes([change1, change2])
        print(f"Inserted IDs: {ids}")
        
        # Query changes
        changes = db.get_changes()
        print(f"All changes: {len(changes)}")
        
        # Get stats
        stats = db.get_stats()
        print(f"Stats: {stats}")
        
        print("Test complete")
