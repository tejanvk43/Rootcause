"""
Configuration management for SystemStateRAG.
Loads settings from environment variables and .env file.
"""

import os
import logging
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv


class Config:
    """Central configuration manager for SystemStateRAG."""
    
    # Default values
    DEFAULTS = {
        'LLM_MODEL': 'phi3:mini',
        'EMBEDDING_MODEL': 'all-MiniLM-L6-v2',
        'DATABASE_PATH': './data/system_changes.db',
        'VECTOR_DB_PATH': './data/chromadb',
        'MODELS_DIR': './models',
        'LOG_LEVEL': 'INFO',
        'FLASK_HOST': '0.0.0.0',
        'FLASK_PORT': '5000',
        'FLASK_DEBUG': 'false',
        'EMBEDDING_INTERVAL': '300',
        'DEBOUNCE_SECONDS': '2',
    }
    
    def __init__(self, env_path: Optional[str] = None):
        """
        Initialize configuration.
        
        Args:
            env_path: Path to .env file. If None, searches in current directory.
        """
        self._project_root = Path(__file__).parent.parent.parent
        
        # Load .env file
        if env_path:
            load_dotenv(env_path)
        else:
            # Try project root first, then current directory
            env_file = self._project_root / '.env'
            if env_file.exists():
                load_dotenv(env_file)
            else:
                load_dotenv()
        
        self._setup_logging()
    
    def _setup_logging(self) -> None:
        """Configure logging based on LOG_LEVEL setting."""
        log_level = self.get('LOG_LEVEL', 'INFO').upper()
        numeric_level = getattr(logging, log_level, logging.INFO)
        
        logging.basicConfig(
            level=numeric_level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
    
    def get(self, key: str, default: Optional[str] = None) -> str:
        """
        Get configuration value.
        
        Args:
            key: Configuration key name
            default: Default value if not found
            
        Returns:
            Configuration value as string
        """
        return os.getenv(key, self.DEFAULTS.get(key, default or ''))
    
    def get_int(self, key: str, default: int = 0) -> int:
        """Get configuration value as integer."""
        try:
            return int(self.get(key, str(default)))
        except ValueError:
            return default
    
    def get_bool(self, key: str, default: bool = False) -> bool:
        """Get configuration value as boolean."""
        value = self.get(key, str(default)).lower()
        return value in ('true', '1', 'yes', 'on')
    
    def get_path(self, key: str) -> Path:
        """
        Get configuration value as Path, resolved relative to project root.
        
        Args:
            key: Configuration key name
            
        Returns:
            Resolved Path object
        """
        path_str = self.get(key)
        path = Path(path_str)
        
        if not path.is_absolute():
            path = self._project_root / path
        
        return path.resolve()
    
    @property
    def llm_model(self) -> str:
        """Get the configured LLM model name."""
        return self.get('LLM_MODEL')
    
    @property
    def embedding_model(self) -> str:
        """Get the configured embedding model name."""
        return self.get('EMBEDDING_MODEL')
    
    @property
    def database_path(self) -> Path:
        """Get the SQLite database path."""
        return self.get_path('DATABASE_PATH')
    
    @property
    def vector_db_path(self) -> Path:
        """Get the ChromaDB storage path."""
        return self.get_path('VECTOR_DB_PATH')
    
    @property
    def models_dir(self) -> Path:
        """Get the models cache directory."""
        return self.get_path('MODELS_DIR')
    
    @property
    def flask_host(self) -> str:
        """Get Flask host address."""
        return self.get('FLASK_HOST')
    
    @property
    def flask_port(self) -> int:
        """Get Flask port number."""
        return self.get_int('FLASK_PORT', 5000)
    
    @property
    def flask_debug(self) -> bool:
        """Get Flask debug mode."""
        return self.get_bool('FLASK_DEBUG')
    
    @property
    def embedding_interval(self) -> int:
        """Get background embedding interval in seconds."""
        return self.get_int('EMBEDDING_INTERVAL', 300)
    
    @property
    def debounce_seconds(self) -> int:
        """Get file change debounce time in seconds."""
        return self.get_int('DEBOUNCE_SECONDS', 2)
    
    @property
    def project_root(self) -> Path:
        """Get the project root directory."""
        return self._project_root
    
    def ensure_directories(self) -> None:
        """Create necessary directories if they don't exist."""
        directories = [
            self.database_path.parent,
            self.vector_db_path,
            self.models_dir,
            self._project_root / 'data',
            self._project_root / 'logs',
        ]
        
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
            logging.debug(f"Ensured directory exists: {directory}")
    
    def __repr__(self) -> str:
        return (
            f"Config(llm={self.llm_model}, "
            f"embedding={self.embedding_model}, "
            f"db={self.database_path})"
        )


# Global config instance
_config: Optional[Config] = None


def get_config() -> Config:
    """Get the global configuration instance."""
    global _config
    if _config is None:
        _config = Config()
    return _config
