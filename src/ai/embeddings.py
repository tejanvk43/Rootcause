"""
Local embeddings using sentence-transformers.
Runs entirely offline without API calls.
"""

import logging
from pathlib import Path
from typing import Optional, List, Union
import numpy as np

logger = logging.getLogger(__name__)


class LocalEmbedder:
    """
    Local text embedder using sentence-transformers.
    
    Uses all-MiniLM-L6-v2 by default (384 dimensions, ~80MB).
    Runs entirely on CPU/GPU without API calls.
    """
    
    DEFAULT_MODEL = "all-MiniLM-L6-v2"
    
    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        cache_folder: Optional[Path] = None,
        device: Optional[str] = None
    ):
        """
        Initialize the local embedder.
        
        Args:
            model_name: Name of the sentence-transformers model
            cache_folder: Directory to cache model files
            device: Device to run on ('cpu', 'cuda', or None for auto)
        """
        self.model_name = model_name
        self.cache_folder = cache_folder
        self._model = None
        self._device = device
        
        logger.info(f"LocalEmbedder initialized with model: {model_name}")
    
    def _load_model(self):
        """Lazy load the model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                
                logger.info(f"Loading embedding model: {self.model_name}")
                
                self._model = SentenceTransformer(
                    self.model_name,
                    cache_folder=str(self.cache_folder) if self.cache_folder else None,
                    device=self._device
                )
                
                # Log model info
                dim = self._model.get_sentence_embedding_dimension()
                logger.info(f"Model loaded: {self.model_name} ({dim} dimensions)")
                
            except Exception as e:
                logger.error(f"Failed to load embedding model: {e}")
                raise
        
        return self._model
    
    @property
    def model(self):
        """Get the loaded model."""
        return self._load_model()
    
    @property
    def dimensions(self) -> int:
        """Get the embedding dimensions."""
        return self.model.get_sentence_embedding_dimension()
    
    def embed_single(self, text: str) -> List[float]:
        """
        Embed a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            List of floats representing the embedding
        """
        if not text or not text.strip():
            return [0.0] * self.dimensions
        
        try:
            embedding = self.model.encode(
                text,
                convert_to_numpy=True,
                normalize_embeddings=True
            )
            return embedding.tolist()
            
        except Exception as e:
            logger.error(f"Embedding failed for text: {e}")
            return [0.0] * self.dimensions
    
    def embed_texts(
        self,
        texts: List[str],
        batch_size: int = 32,
        show_progress: bool = False
    ) -> List[List[float]]:
        """
        Embed multiple texts.
        
        Args:
            texts: List of texts to embed
            batch_size: Batch size for processing
            show_progress: Whether to show progress bar
            
        Returns:
            List of embeddings
        """
        if not texts:
            return []
        
        # Replace empty texts with placeholder
        processed_texts = [t if t and t.strip() else " " for t in texts]
        
        try:
            embeddings = self.model.encode(
                processed_texts,
                batch_size=batch_size,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=show_progress
            )
            
            return embeddings.tolist()
            
        except Exception as e:
            logger.error(f"Batch embedding failed: {e}")
            # Fall back to individual embeddings
            return [self.embed_single(t) for t in texts]
    
    def similarity(self, text1: str, text2: str) -> float:
        """
        Calculate cosine similarity between two texts.
        
        Args:
            text1: First text
            text2: Second text
            
        Returns:
            Cosine similarity score (0 to 1)
        """
        emb1 = np.array(self.embed_single(text1))
        emb2 = np.array(self.embed_single(text2))
        
        # Cosine similarity (already normalized, so just dot product)
        return float(np.dot(emb1, emb2))
    
    def get_chromadb_embedding_function(self):
        """
        Get an embedding function compatible with ChromaDB.
        
        Returns:
            ChromaDB-compatible embedding function
        """
        from chromadb.api.types import EmbeddingFunction, Documents, Embeddings
        
        class SentenceTransformerEmbeddingFunction(EmbeddingFunction):
            def __init__(self, embedder: 'LocalEmbedder'):
                self._embedder = embedder
            
            def __call__(self, input: Documents) -> Embeddings:
                return self._embedder.embed_texts(list(input))
        
        return SentenceTransformerEmbeddingFunction(self)
    
    def warm_up(self) -> None:
        """
        Warm up the model by running a dummy embedding.
        
        Call this at startup to avoid latency on first real request.
        """
        logger.info("Warming up embedding model...")
        self.embed_single("Warm up query for the embedding model.")
        logger.info("Embedding model ready")


# Module-level convenience functions
_default_embedder: Optional[LocalEmbedder] = None


def get_embedder(
    model_name: str = LocalEmbedder.DEFAULT_MODEL,
    cache_folder: Optional[Path] = None
) -> LocalEmbedder:
    """
    Get or create a default embedder instance.
    
    Args:
        model_name: Model to use
        cache_folder: Cache directory
        
    Returns:
        LocalEmbedder instance
    """
    global _default_embedder
    
    if _default_embedder is None or _default_embedder.model_name != model_name:
        _default_embedder = LocalEmbedder(model_name, cache_folder)
    
    return _default_embedder


def embed_text(text: str) -> List[float]:
    """Embed a single text using the default embedder."""
    return get_embedder().embed_single(text)


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Embed multiple texts using the default embedder."""
    return get_embedder().embed_texts(texts)


if __name__ == "__main__":
    # Test embeddings
    logging.basicConfig(level=logging.DEBUG)
    
    embedder = LocalEmbedder()
    embedder.warm_up()
    
    # Test single embedding
    text = "The nginx service stopped unexpectedly due to a configuration error."
    embedding = embedder.embed_single(text)
    print(f"Single embedding: {len(embedding)} dimensions")
    print(f"First 5 values: {embedding[:5]}")
    
    # Test batch embedding
    texts = [
        "Service nginx started successfully",
        "Configuration file modified",
        "Error: port 80 already in use",
    ]
    embeddings = embedder.embed_texts(texts)
    print(f"\nBatch embeddings: {len(embeddings)} texts")
    
    # Test similarity
    sim = embedder.similarity(
        "nginx service crashed",
        "web server stopped working"
    )
    print(f"\nSimilarity score: {sim:.4f}")
    
    print("\nTest complete")
