"""
ChromaDB vector store for semantic search over system changes.
Uses local embeddings for privacy and offline operation.
"""

import logging
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable
import hashlib

import chromadb
from chromadb.config import Settings

from ..monitors.base_monitor import ChangeEvent

logger = logging.getLogger(__name__)


class LocalVectorStore:
    """
    Vector store using ChromaDB with local embeddings.
    
    Provides semantic search over system changes using
    sentence-transformers embeddings stored in ChromaDB.
    """
    
    COLLECTION_NAME = "system_changes"
    
    def __init__(
        self,
        persist_directory: Path | str,
        embedding_function: Optional[Callable] = None
    ):
        """
        Initialize the vector store.
        
        Args:
            persist_directory: Directory to persist ChromaDB data
            embedding_function: Optional custom embedding function
        """
        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        
        # Initialize ChromaDB client with persistence
        self._client = chromadb.PersistentClient(
            path=str(self.persist_directory),
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # Store the embedding function
        self._embedding_function = embedding_function
        
        # Get or create collection
        self._collection = self._get_or_create_collection()
        
        logger.info(f"Vector store initialized: {self.persist_directory}")
        logger.info(f"Collection has {self._collection.count()} documents")
    
    def _get_or_create_collection(self):
        """Get or create the ChromaDB collection."""
        # If we have a custom embedding function, use it
        if self._embedding_function:
            return self._client.get_or_create_collection(
                name=self.COLLECTION_NAME,
                embedding_function=self._embedding_function,
                metadata={"hnsw:space": "cosine"}
            )
        else:
            # Use default embedding function (will need to provide embeddings manually)
            return self._client.get_or_create_collection(
                name=self.COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
    
    def set_embedding_function(self, embedding_function: Callable) -> None:
        """
        Set the embedding function after initialization.
        
        Args:
            embedding_function: Callable that takes texts and returns embeddings
        """
        self._embedding_function = embedding_function
        # Recreate collection with new embedding function
        self._collection = self._get_or_create_collection()
    
    def _generate_id(self, change: ChangeEvent) -> str:
        """Generate a unique ID for a change."""
        # Use a hash of key fields to ensure uniqueness
        content = f"{change.timestamp}:{change.category}:{change.component}:{change.change_type}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _change_to_document(self, change: ChangeEvent) -> str:
        """
        Convert a ChangeEvent to a document string for embedding.
        
        Args:
            change: The ChangeEvent to convert
            
        Returns:
            Formatted string suitable for embedding
        """
        # Build a descriptive text that captures the essence of the change
        details_str = ""
        if change.details:
            important_keys = ['message', 'file_path', 'reason', 'error', 'description']
            for key in important_keys:
                if key in change.details and change.details[key]:
                    details_str += f" {change.details[key]}"
            
            # Add other details
            for key, value in change.details.items():
                if key not in important_keys and value:
                    details_str += f" {key}: {value}"
        
        return (
            f"On {change.timestamp}, the system detected a {change.change_type} "
            f"event for {change.component} ({change.category}). "
            f"Severity: {change.severity}.{details_str}"
        ).strip()
    
    def _change_to_metadata(self, change: ChangeEvent) -> Dict[str, Any]:
        """Convert a ChangeEvent to ChromaDB metadata."""
        # ChromaDB metadata must be primitive types
        metadata = {
            'timestamp': change.timestamp,
            'platform': change.platform,
            'category': change.category,
            'component': change.component,
            'change_type': change.change_type,
            'severity': change.severity,
        }
        
        # Add selected details as metadata
        if change.details:
            for key in ['file_path', 'message', 'event_id']:
                if key in change.details:
                    metadata[f'detail_{key}'] = str(change.details[key])[:500]
        
        if change.id:
            metadata['db_id'] = change.id
        
        return metadata
    
    def add_change(self, change: ChangeEvent, embedding: Optional[List[float]] = None) -> str:
        """
        Add a single change to the vector store.
        
        Args:
            change: The ChangeEvent to add
            embedding: Pre-computed embedding (optional if embedding_function is set)
            
        Returns:
            The ID of the added document
        """
        doc_id = self._generate_id(change)
        document = self._change_to_document(change)
        metadata = self._change_to_metadata(change)
        
        try:
            if embedding:
                self._collection.add(
                    ids=[doc_id],
                    documents=[document],
                    metadatas=[metadata],
                    embeddings=[embedding]
                )
            else:
                self._collection.add(
                    ids=[doc_id],
                    documents=[document],
                    metadatas=[metadata]
                )
            
            logger.debug(f"Added change to vector store: {doc_id}")
            return doc_id
            
        except Exception as e:
            # Handle duplicate IDs gracefully
            if "already exists" in str(e).lower():
                logger.debug(f"Change already in vector store: {doc_id}")
                return doc_id
            raise
    
    def add_changes(
        self,
        changes: List[ChangeEvent],
        embeddings: Optional[List[List[float]]] = None
    ) -> List[str]:
        """
        Add multiple changes to the vector store.
        
        Args:
            changes: List of ChangeEvents to add
            embeddings: Pre-computed embeddings (optional)
            
        Returns:
            List of document IDs
        """
        if not changes:
            return []
        
        ids = [self._generate_id(c) for c in changes]
        documents = [self._change_to_document(c) for c in changes]
        metadatas = [self._change_to_metadata(c) for c in changes]
        
        try:
            if embeddings:
                self._collection.add(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas,
                    embeddings=embeddings
                )
            else:
                self._collection.add(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas
                )
            
            logger.info(f"Added {len(changes)} changes to vector store")
            return ids
            
        except Exception as e:
            # If batch add fails (e.g., duplicates), try one by one
            logger.warning(f"Batch add failed, trying individually: {e}")
            successful_ids = []
            for i, change in enumerate(changes):
                try:
                    emb = embeddings[i] if embeddings else None
                    doc_id = self.add_change(change, emb)
                    successful_ids.append(doc_id)
                except Exception as inner_e:
                    logger.error(f"Failed to add change: {inner_e}")
            return successful_ids
    
    def search(
        self,
        query: str,
        query_embedding: Optional[List[float]] = None,
        top_k: int = 5,
        category: Optional[str] = None,
        component: Optional[str] = None,
        severity: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant changes.
        
        Args:
            query: Search query text
            query_embedding: Pre-computed query embedding (optional)
            top_k: Number of results to return
            category: Filter by category
            component: Filter by component
            severity: Filter by severity
            
        Returns:
            List of search results with similarity scores
        """
        # Build where clause for filtering
        where = None
        where_conditions = []
        
        if category:
            where_conditions.append({"category": category})
        if component:
            where_conditions.append({"component": {"$contains": component}})
        if severity:
            where_conditions.append({"severity": severity})
        
        if len(where_conditions) == 1:
            where = where_conditions[0]
        elif len(where_conditions) > 1:
            where = {"$and": where_conditions}
        
        try:
            if query_embedding:
                results = self._collection.query(
                    query_embeddings=[query_embedding],
                    n_results=top_k,
                    where=where,
                    include=["documents", "metadatas", "distances"]
                )
            else:
                results = self._collection.query(
                    query_texts=[query],
                    n_results=top_k,
                    where=where,
                    include=["documents", "metadatas", "distances"]
                )
            
            # Format results
            formatted = []
            if results and results['ids'] and results['ids'][0]:
                for i, doc_id in enumerate(results['ids'][0]):
                    # Convert distance to similarity (cosine distance -> similarity)
                    distance = results['distances'][0][i] if results['distances'] else 0
                    similarity = 1 - distance  # For cosine distance
                    
                    formatted.append({
                        'id': doc_id,
                        'document': results['documents'][0][i] if results['documents'] else '',
                        'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                        'similarity': max(0, min(1, similarity)),  # Clamp to [0, 1]
                        'distance': distance,
                    })
            
            logger.debug(f"Search found {len(formatted)} results for query: {query[:50]}...")
            return formatted
            
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    def get_count(self) -> int:
        """Get the number of documents in the collection."""
        return self._collection.count()
    
    def delete_all(self) -> None:
        """Delete all documents from the collection."""
        try:
            self._client.delete_collection(self.COLLECTION_NAME)
            self._collection = self._get_or_create_collection()
            logger.warning("Vector store cleared")
        except Exception as e:
            logger.error(f"Failed to clear vector store: {e}")
    
    def get_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """Get a document by ID."""
        try:
            results = self._collection.get(
                ids=[doc_id],
                include=["documents", "metadatas"]
            )
            
            if results and results['ids']:
                return {
                    'id': results['ids'][0],
                    'document': results['documents'][0] if results['documents'] else '',
                    'metadata': results['metadatas'][0] if results['metadatas'] else {},
                }
            return None
            
        except Exception as e:
            logger.error(f"Failed to get document {doc_id}: {e}")
            return None


if __name__ == "__main__":
    # Test vector store
    import tempfile
    
    logging.basicConfig(level=logging.DEBUG)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        store = LocalVectorStore(tmpdir)
        
        # Create test changes
        changes = [
            ChangeEvent.create(
                category="service",
                component="nginx",
                change_type="stopped",
                details={"message": "Service stopped unexpectedly"},
                severity="error"
            ),
            ChangeEvent.create(
                category="file",
                component="nginx",
                change_type="modified",
                details={"file_path": "/etc/nginx/nginx.conf", "message": "Configuration changed"}
            ),
            ChangeEvent.create(
                category="service",
                component="apache",
                change_type="started",
                details={"message": "Service started on port 80"}
            ),
        ]
        
        # Add changes (without embeddings for testing)
        # Note: In production, you'd provide embeddings
        store.add_changes(changes)
        
        print(f"Collection count: {store.get_count()}")
        
        # Search
        results = store.search("nginx service stopped", top_k=2)
        print(f"Search results: {len(results)}")
        for r in results:
            print(f"  - {r['metadata'].get('component')}: {r['similarity']:.3f}")
        
        print("Test complete")
