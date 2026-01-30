"""
Content-addressed object store for SystemStateVCS.
Objects are identified by SHA256 hash of their canonical content.
"""

import gzip
import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Literal

logger = logging.getLogger(__name__)


class ObjectType:
    """Valid object types in the store."""
    FILE = "file"
    SERVICE = "service"
    PORT = "port"
    PACKAGE = "package"
    CONFIG = "config"


class StateObject:
    """
    Immutable state object with content-addressed identity.
    
    Object format:
    {
        "type": "file | service | port | package | config",
        "source": identifier (path, service name, port number),
        "data": {...},
        "timestamp": ISO8601
    }
    """
    
    __slots__ = ('type', 'source', 'data', 'timestamp', '_hash', '_canonical')
    
    def __init__(
        self,
        obj_type: str,
        source: str,
        data: Dict[str, Any],
        timestamp: Optional[str] = None
    ):
        self.type = obj_type
        self.source = source
        self.data = data
        self.timestamp = timestamp or datetime.now().isoformat()
        self._hash: Optional[str] = None
        self._canonical: Optional[str] = None
    
    def canonical_json(self) -> str:
        """
        Generate canonical JSON representation.
        Keys sorted, no whitespace, UTF-8.
        """
        if self._canonical is None:
            obj = {
                "type": self.type,
                "source": self.source,
                "data": self.data,
                "timestamp": self.timestamp
            }
            self._canonical = json.dumps(obj, sort_keys=True, separators=(',', ':'))
        return self._canonical
    
    @property
    def hash(self) -> str:
        """SHA256 hash of canonical content. This IS the object identity."""
        if self._hash is None:
            content = self.canonical_json().encode('utf-8')
            self._hash = hashlib.sha256(content).hexdigest()
        return self._hash
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "type": self.type,
            "source": self.source,
            "data": self.data,
            "timestamp": self.timestamp,
            "hash": self.hash
        }
    
    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> 'StateObject':
        """Reconstruct from dictionary."""
        return cls(
            obj_type=d["type"],
            source=d["source"],
            data=d["data"],
            timestamp=d.get("timestamp")
        )
    
    def __eq__(self, other):
        if not isinstance(other, StateObject):
            return False
        return self.hash == other.hash
    
    def __hash__(self):
        return hash(self.hash)
    
    def __repr__(self):
        return f"StateObject({self.type}:{self.source}@{self.hash[:8]})"


class ObjectStore:
    """
    Content-addressed object store.
    
    - Objects are stored by their SHA256 hash
    - Duplicate objects are never stored twice
    - Objects are compressed with gzip
    - Immutable: objects cannot be modified once stored
    """
    
    def __init__(self, store_path: Path | str):
        """
        Initialize the object store.
        
        Args:
            store_path: Directory to store objects
        """
        self.store_path = Path(store_path)
        self.objects_dir = self.store_path / "objects"
        self.objects_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"ObjectStore initialized at {self.store_path}")
    
    def _object_path(self, obj_hash: str) -> Path:
        """
        Get filesystem path for an object.
        Uses git-style sharding: first 2 chars as directory.
        """
        return self.objects_dir / obj_hash[:2] / obj_hash[2:]
    
    def exists(self, obj_hash: str) -> bool:
        """Check if an object exists in the store."""
        return self._object_path(obj_hash).exists()
    
    def store(self, obj: StateObject) -> str:
        """
        Store an object in the object store.
        
        Args:
            obj: StateObject to store
            
        Returns:
            Object hash (SHA256)
        """
        obj_hash = obj.hash
        obj_path = self._object_path(obj_hash)
        
        # Don't store duplicates
        if obj_path.exists():
            logger.debug(f"Object {obj_hash[:8]} already exists, skipping")
            return obj_hash
        
        # Create shard directory
        obj_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Compress and write
        canonical = obj.canonical_json().encode('utf-8')
        compressed = gzip.compress(canonical, compresslevel=6)
        
        obj_path.write_bytes(compressed)
        logger.debug(f"Stored object {obj_hash[:8]} ({len(canonical)} -> {len(compressed)} bytes)")
        
        return obj_hash
    
    def retrieve(self, obj_hash: str) -> Optional[StateObject]:
        """
        Retrieve an object by hash.
        
        Args:
            obj_hash: SHA256 hash of the object
            
        Returns:
            StateObject or None if not found
        """
        obj_path = self._object_path(obj_hash)
        
        if not obj_path.exists():
            logger.warning(f"Object {obj_hash[:8]} not found")
            return None
        
        try:
            compressed = obj_path.read_bytes()
            canonical = gzip.decompress(compressed)
            data = json.loads(canonical.decode('utf-8'))
            
            obj = StateObject.from_dict(data)
            
            # Verify hash integrity
            if obj.hash != obj_hash:
                logger.error(f"Hash mismatch for {obj_hash[:8]}: got {obj.hash[:8]}")
                return None
            
            return obj
            
        except Exception as e:
            logger.error(f"Failed to retrieve object {obj_hash[:8]}: {e}")
            return None
    
    def store_batch(self, objects: List[StateObject]) -> List[str]:
        """
        Store multiple objects efficiently.
        
        Args:
            objects: List of StateObjects to store
            
        Returns:
            List of object hashes
        """
        return [self.store(obj) for obj in objects]
    
    def list_objects(self) -> List[str]:
        """List all object hashes in the store."""
        hashes = []
        for shard_dir in self.objects_dir.iterdir():
            if shard_dir.is_dir() and len(shard_dir.name) == 2:
                for obj_file in shard_dir.iterdir():
                    if obj_file.is_file():
                        hashes.append(shard_dir.name + obj_file.name)
        return sorted(hashes)
    
    def count(self) -> int:
        """Count total objects in the store."""
        return len(self.list_objects())
    
    def gc_unreferenced(self, referenced_hashes: set) -> int:
        """
        Garbage collect unreferenced objects.
        
        Args:
            referenced_hashes: Set of hashes that should be kept
            
        Returns:
            Number of objects deleted
        """
        deleted = 0
        for obj_hash in self.list_objects():
            if obj_hash not in referenced_hashes:
                obj_path = self._object_path(obj_hash)
                obj_path.unlink()
                deleted += 1
                logger.debug(f"GC deleted {obj_hash[:8]}")
        
        # Clean empty shard directories
        for shard_dir in self.objects_dir.iterdir():
            if shard_dir.is_dir() and not any(shard_dir.iterdir()):
                shard_dir.rmdir()
        
        logger.info(f"GC deleted {deleted} unreferenced objects")
        return deleted


# Factory functions for creating StateObjects from system state

def create_file_object(
    file_path: str,
    content_hash: Optional[str] = None,
    content: Optional[str] = None,
    permissions: Optional[str] = None,
    owner: Optional[str] = None,
    size: Optional[int] = None,
    mtime: Optional[str] = None
) -> StateObject:
    """Create a StateObject for a file."""
    data = {}
    if content_hash:
        data["content_hash"] = content_hash
    if content:
        data["content"] = content
    if permissions:
        data["permissions"] = permissions
    if owner:
        data["owner"] = owner
    if size is not None:
        data["size"] = size
    if mtime:
        data["mtime"] = mtime
    
    return StateObject(
        obj_type=ObjectType.FILE,
        source=file_path,
        data=data
    )


def create_service_object(
    service_name: str,
    status: str,
    pid: Optional[int] = None,
    enabled: Optional[bool] = None,
    description: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None
) -> StateObject:
    """Create a StateObject for a service."""
    data = {"status": status}
    if pid is not None:
        data["pid"] = pid
    if enabled is not None:
        data["enabled"] = enabled
    if description:
        data["description"] = description
    if extra:
        data.update(extra)
    
    return StateObject(
        obj_type=ObjectType.SERVICE,
        source=service_name,
        data=data
    )


def create_port_object(
    port: int,
    protocol: str = "tcp",
    state: str = "listening",
    process: Optional[str] = None,
    pid: Optional[int] = None,
    address: str = "0.0.0.0"
) -> StateObject:
    """Create a StateObject for a network port."""
    data = {
        "protocol": protocol,
        "state": state,
        "address": address
    }
    if process:
        data["process"] = process
    if pid is not None:
        data["pid"] = pid
    
    return StateObject(
        obj_type=ObjectType.PORT,
        source=str(port),
        data=data
    )


def create_package_object(
    package_name: str,
    version: str,
    installed: bool = True,
    manager: str = "unknown"
) -> StateObject:
    """Create a StateObject for an installed package."""
    return StateObject(
        obj_type=ObjectType.PACKAGE,
        source=package_name,
        data={
            "version": version,
            "installed": installed,
            "manager": manager
        }
    )
