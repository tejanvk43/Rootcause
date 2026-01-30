"""
Model manager for SystemStateRAG.
Handles downloading, verifying, and loading local AI models.
"""

import os
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


def get_ollama_client():
    """Get Ollama client configured with custom host if set."""
    import ollama
    host = os.getenv('OLLAMA_HOST', 'http://localhost:11434')
    return ollama.Client(host=host)


class ModelManager:
    """Manages local AI models (Ollama LLM and sentence-transformers)."""
    
    # Supported LLM models via Ollama
    SUPPORTED_LLMS = {
        'phi3:mini': {
            'description': 'Phi-3 Mini (3.8B params, ~2.3GB) - Fastest, recommended',
            'size': '2.3GB',
            'recommended': True,
        },
        'mistral:7b': {
            'description': 'Mistral 7B - Good balance of speed and quality',
            'size': '4.1GB',
            'recommended': False,
        },
        'llama3.1:8b': {
            'description': 'Llama 3.1 8B - High quality, slower',
            'size': '4.7GB',
            'recommended': False,
        },
    }
    
    # Supported embedding models
    SUPPORTED_EMBEDDINGS = {
        'all-MiniLM-L6-v2': {
            'description': 'MiniLM L6 (384 dims, ~80MB) - Fastest, recommended',
            'dimensions': 384,
            'size': '80MB',
            'recommended': True,
        },
        'all-mpnet-base-v2': {
            'description': 'MPNet Base (768 dims, ~420MB) - Higher quality',
            'dimensions': 768,
            'size': '420MB',
            'recommended': False,
        },
    }
    
    def __init__(self, models_dir: Optional[Path] = None):
        """
        Initialize the model manager.
        
        Args:
            models_dir: Directory to cache models. If None, uses default cache.
        """
        self.models_dir = models_dir
        self._embedder = None
        self._ollama_available = None
        
        if models_dir:
            models_dir.mkdir(parents=True, exist_ok=True)
    
    def check_ollama_connection(self) -> bool:
        """
        Check if Ollama is running and accessible.
        
        Returns:
            True if Ollama is available, False otherwise
        """
        if self._ollama_available is not None:
            return self._ollama_available
        
        try:
            client = get_ollama_client()
            response = client.list()
            # Handle both old dict-style and new ListResponse object
            if hasattr(response, 'models'):
                models_list = response.models or []
            elif isinstance(response, dict):
                models_list = response.get('models', [])
            else:
                models_list = []
            self._ollama_available = True
            logger.info(f"Ollama is running. Available models: {len(models_list)}")
            return True
        except Exception as e:
            self._ollama_available = False
            logger.error(f"Ollama is not available: {e}")
            logger.error("Please install and start Ollama: https://ollama.ai")
            return False
    
    def list_ollama_models(self) -> List[Dict[str, Any]]:
        """
        List all models available in Ollama.
        
        Returns:
            List of model information dictionaries
        """
        if not self.check_ollama_connection():
            return []
        
        try:
            client = get_ollama_client()
            response = client.list()
            # Handle both old dict-style and new ListResponse object
            if hasattr(response, 'models'):
                models_list = response.models or []
            elif isinstance(response, dict):
                models_list = response.get('models', [])
            else:
                models_list = []
            # Convert model objects to dicts if needed
            result = []
            for m in models_list:
                if hasattr(m, 'model'):
                    result.append({'name': m.model, 'model': m.model})
                elif isinstance(m, dict):
                    result.append(m)
                else:
                    result.append({'name': str(m)})
            return result
        except Exception as e:
            logger.error(f"Failed to list Ollama models: {e}")
            return []
    
    def is_llm_available(self, model_name: str) -> bool:
        """
        Check if a specific LLM is downloaded in Ollama.
        
        Args:
            model_name: Name of the model (e.g., 'phi3:mini')
            
        Returns:
            True if model is available
        """
        models = self.list_ollama_models()
        # Normalize the search name (remove :latest suffix if present)
        search_name = model_name.replace(':latest', '')
        search_base = search_name.split(':')[0]
        
        for model in models:
            model_full_name = model.get('name', '') or model.get('model', '')
            # Normalize the installed model name
            model_normalized = model_full_name.replace(':latest', '')
            model_base = model_normalized.split(':')[0]
            
            # Check for exact match or base name match with tag
            if model_normalized == search_name or model_full_name == model_name:
                return True
            # Also check if base names match and tags match (phi3:mini matches phi3:mini:latest)
            if model_base == search_base and (search_name in model_normalized or model_normalized in search_name):
                return True
        return False
    
    def pull_llm(self, model_name: str, progress_callback: Optional[callable] = None) -> bool:
        """
        Download an LLM model via Ollama.
        
        Args:
            model_name: Name of the model to download
            progress_callback: Optional callback for progress updates
            
        Returns:
            True if successful
        """
        if not self.check_ollama_connection():
            return False
        
        try:
            import ollama
            logger.info(f"Pulling model: {model_name}")
            
            # Pull with streaming for progress
            for progress in ollama.pull(model_name, stream=True):
                if progress_callback:
                    progress_callback(progress)
                # Handle both dict and object-style progress
                if hasattr(progress, 'status'):
                    status = progress.status or ''
                    completed = progress.completed or 0
                    total = progress.total or 0
                elif isinstance(progress, dict):
                    status = progress.get('status', '')
                    completed = progress.get('completed') or 0
                    total = progress.get('total') or 0
                else:
                    status = ''
                    completed = 0
                    total = 0
                if 'pulling' in status and total and total > 0:
                    pct = (completed / total) * 100
                    logger.debug(f"Download progress: {pct:.1f}%")
            
            logger.info(f"Successfully pulled model: {model_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to pull model {model_name}: {e}")
            return False
    
    def load_embedding_model(self, model_name: str = 'all-MiniLM-L6-v2'):
        """
        Load a sentence-transformers embedding model.
        
        Args:
            model_name: Name of the model to load
            
        Returns:
            SentenceTransformer model instance
        """
        try:
            from sentence_transformers import SentenceTransformer
            
            cache_folder = str(self.models_dir) if self.models_dir else None
            
            logger.info(f"Loading embedding model: {model_name}")
            model = SentenceTransformer(
                model_name,
                cache_folder=cache_folder
            )
            
            logger.info(f"Embedding model loaded: {model_name}")
            return model
            
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            raise
    
    def test_llm(self, model_name: str) -> Dict[str, Any]:
        """
        Test an LLM model with a simple prompt.
        
        Args:
            model_name: Name of the model to test
            
        Returns:
            Dictionary with test results
        """
        if not self.check_ollama_connection():
            return {'success': False, 'error': 'Ollama not available'}
        
        try:
            import ollama
            
            response = ollama.chat(
                model=model_name,
                messages=[{
                    'role': 'user',
                    'content': 'Say "Hello, SystemStateRAG!" in exactly those words.'
                }],
                options={'temperature': 0}
            )
            
            return {
                'success': True,
                'model': model_name,
                'response': response['message']['content'],
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def test_embedding(self, model_name: str = 'all-MiniLM-L6-v2') -> Dict[str, Any]:
        """
        Test an embedding model.
        
        Args:
            model_name: Name of the model to test
            
        Returns:
            Dictionary with test results
        """
        try:
            model = self.load_embedding_model(model_name)
            
            test_text = "Testing SystemStateRAG embedding model."
            embedding = model.encode(test_text)
            
            return {
                'success': True,
                'model': model_name,
                'dimensions': len(embedding),
                'sample_values': embedding[:5].tolist(),
            }
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def get_recommended_models(self) -> Dict[str, str]:
        """
        Get the recommended models.
        
        Returns:
            Dictionary with 'llm' and 'embedding' model names
        """
        llm = next(
            (name for name, info in self.SUPPORTED_LLMS.items() if info['recommended']),
            'phi3:mini'
        )
        embedding = next(
            (name for name, info in self.SUPPORTED_EMBEDDINGS.items() if info['recommended']),
            'all-MiniLM-L6-v2'
        )
        return {'llm': llm, 'embedding': embedding}
    
    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about all supported models.
        
        Returns:
            Dictionary with LLM and embedding model information
        """
        return {
            'llms': self.SUPPORTED_LLMS,
            'embeddings': self.SUPPORTED_EMBEDDINGS,
            'recommended': self.get_recommended_models(),
        }


if __name__ == "__main__":
    # Test model manager
    logging.basicConfig(level=logging.DEBUG)
    manager = ModelManager()
    
    print("Checking Ollama connection...")
    if manager.check_ollama_connection():
        print("Ollama is available!")
        print(f"Models: {manager.list_ollama_models()}")
    else:
        print("Ollama is not available.")
    
    print("\nModel info:")
    print(manager.get_model_info())
