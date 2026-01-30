"""
Main entry point for SystemStateRAG.
Initializes all components and starts the application.
"""

import argparse
import logging
import signal
import sys
import threading
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.utils.config import Config
from src.utils.platform_detector import PlatformDetector
from src.utils.model_manager import ModelManager
from src.monitors.base_monitor import ChangeEvent
from src.monitors.file_monitor import FileMonitor
from src.storage.database import Database
from src.storage.vector_store import LocalVectorStore
from src.ai.embeddings import LocalEmbedder
from src.ai.reasoning import LocalReasoner
from src.web.app import create_app


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class SystemStateRAG:
    """Main application class that coordinates all components."""
    
    def __init__(self, config: Config):
        """
        Initialize the application.
        
        Args:
            config: Configuration instance
        """
        self.config = config
        self.config.ensure_directories()
        
        # Components
        self.platform_detector = PlatformDetector()
        self.model_manager = None
        self.database = None
        self.vector_store = None
        self.embedder = None
        self.reasoner = None
        self.monitor = None
        self.flask_app = None
        
        # State
        self._running = False
        self._embedding_thread = None
        
    def initialize(self) -> bool:
        """
        Initialize all components.
        
        Returns:
            True if initialization successful
        """
        logger.info("=" * 60)
        logger.info("SystemStateRAG - System Monitoring & AI Troubleshooting")
        logger.info("=" * 60)
        
        # Detect platform
        platform_info = self.platform_detector.detect()
        logger.info(f"Platform: {platform_info.os_name} {platform_info.os_version}")
        
        # Initialize model manager
        logger.info("Initializing model manager...")
        self.model_manager = ModelManager(self.config.models_dir)
        
        # Check Ollama
        if not self.model_manager.check_ollama_connection():
            logger.error("=" * 60)
            logger.error("Ollama is not running!")
            logger.error("Please install and start Ollama:")
            logger.error("  1. Download from https://ollama.ai")
            logger.error("  2. Run: ollama serve")
            logger.error("  3. Pull model: ollama pull phi3:mini")
            logger.error("=" * 60)
            return False
        
        # Check if LLM model is available
        if not self.model_manager.is_llm_available(self.config.llm_model):
            logger.warning(f"Model {self.config.llm_model} not found. Pulling...")
            if not self.model_manager.pull_llm(self.config.llm_model):
                logger.error(f"Failed to pull model {self.config.llm_model}")
                return False
        
        # Initialize database
        logger.info(f"Initializing database: {self.config.database_path}")
        self.database = Database(self.config.database_path)
        
        # Initialize embedder
        logger.info(f"Loading embedding model: {self.config.embedding_model}")
        self.embedder = LocalEmbedder(
            model_name=self.config.embedding_model,
            cache_folder=self.config.models_dir
        )
        self.embedder.warm_up()
        
        # Initialize vector store
        logger.info(f"Initializing vector store: {self.config.vector_db_path}")
        self.vector_store = LocalVectorStore(
            persist_directory=self.config.vector_db_path,
            embedding_function=self.embedder.get_chromadb_embedding_function()
        )
        
        # Initialize reasoner
        logger.info(f"Initializing LLM reasoner: {self.config.llm_model}")
        self.reasoner = LocalReasoner(
            model_name=self.config.llm_model,
            temperature=0.1
        )
        
        # Initialize monitor based on platform
        logger.info("Initializing system monitor...")
        self._initialize_monitor(platform_info)
        
        # Load demo data if database is empty
        stats = self.database.get_stats()
        if stats['total_changes'] == 0:
            logger.info("Loading demo data...")
            self._load_demo_data()
        
        logger.info("=" * 60)
        logger.info("Initialization complete!")
        logger.info(f"  Database: {stats['total_changes']} changes")
        logger.info(f"  Vector store: {self.vector_store.get_count()} documents")
        logger.info(f"  LLM: {self.config.llm_model}")
        logger.info("=" * 60)
        
        return True
    
    def _initialize_monitor(self, platform_info) -> None:
        """Initialize the appropriate monitor for the platform."""
        if platform_info.is_windows:
            from src.monitors.windows_monitor import WindowsMonitor
            self.monitor = WindowsMonitor(
                config_paths=platform_info.config_paths,
                debounce_seconds=self.config.debounce_seconds
            )
        else:
            from src.monitors.linux_monitor import LinuxMonitor
            self.monitor = LinuxMonitor(
                config_paths=platform_info.config_paths,
                debounce_seconds=self.config.debounce_seconds
            )
        
        # Add callback to save changes to database
        self.monitor.add_callback(self._on_change_detected)
    
    def _on_change_detected(self, change: ChangeEvent) -> None:
        """Handle newly detected change."""
        try:
            # Save to database
            change_id = self.database.insert_change(change)
            logger.info(f"Change detected: {change.component} - {change.change_type} (id={change_id})")
        except Exception as e:
            logger.error(f"Failed to save change: {e}")
    
    def _load_demo_data(self) -> None:
        """Load demo data from JSON file."""
        demo_file = self.config.project_root / 'data' / 'demo_logs.json'
        
        if not demo_file.exists():
            logger.warning("Demo data file not found, generating...")
            self._generate_demo_data()
            return
        
        try:
            import json
            with open(demo_file, 'r') as f:
                demo_data = json.load(f)
            
            changes = []
            for item in demo_data.get('changes', []):
                change = ChangeEvent.from_dict(item)
                changes.append(change)
            
            if changes:
                # Insert into database
                ids = self.database.insert_changes(changes)
                logger.info(f"Loaded {len(ids)} demo changes")
                
                # Index in vector store
                self._index_changes(changes)
                
        except Exception as e:
            logger.error(f"Failed to load demo data: {e}")
            self._generate_demo_data()
    
    def _generate_demo_data(self) -> None:
        """Generate demo data for testing."""
        from datetime import datetime, timedelta
        import random
        
        logger.info("Generating demo data...")
        
        base_time = datetime.now() - timedelta(hours=24)
        changes = []
        
        # Scenario 1: Port conflict
        t = base_time + timedelta(hours=1)
        changes.extend([
            ChangeEvent.create(
                category="service", component="apache", change_type="started",
                details={"message": "Apache started successfully on port 80", "port": 80},
                severity="info", timestamp=t
            ),
            ChangeEvent.create(
                category="service", component="nginx", change_type="error",
                details={"message": "Failed to bind to port 80: Address already in use", "error": "EADDRINUSE"},
                severity="error", timestamp=t + timedelta(minutes=5)
            ),
        ])
        
        # Scenario 2: Config syntax error
        t = base_time + timedelta(hours=3)
        changes.extend([
            ChangeEvent.create(
                category="file", component="nginx", change_type="modified",
                details={"file_path": "/etc/nginx/nginx.conf", "message": "Configuration file modified"},
                severity="info", timestamp=t
            ),
            ChangeEvent.create(
                category="service", component="nginx", change_type="error",
                details={"message": "nginx: [emerg] unexpected '}' in /etc/nginx/nginx.conf:45", "error": "syntax error"},
                severity="error", timestamp=t + timedelta(seconds=30)
            ),
        ])
        
        # Scenario 3: SSL certificate expiration
        t = base_time + timedelta(hours=6)
        changes.extend([
            ChangeEvent.create(
                category="file", component="ssl", change_type="warning",
                details={"file_path": "/etc/ssl/certs/server.crt", "message": "SSL certificate expires in 7 days"},
                severity="warning", timestamp=t
            ),
            ChangeEvent.create(
                category="service", component="nginx", change_type="warning",
                details={"message": "SSL certificate verification warning", "error": "certificate near expiration"},
                severity="warning", timestamp=t + timedelta(hours=1)
            ),
        ])
        
        # Scenario 4: Permission denied
        t = base_time + timedelta(hours=10)
        changes.extend([
            ChangeEvent.create(
                category="file", component="app", change_type="error",
                details={"file_path": "/var/log/app/access.log", "message": "Permission denied writing to log file"},
                severity="error", timestamp=t
            ),
            ChangeEvent.create(
                category="service", component="app", change_type="error",
                details={"message": "Application crashed: cannot write to log file", "error": "EACCES"},
                severity="error", timestamp=t + timedelta(seconds=5)
            ),
        ])
        
        # Scenario 5: Database dependency failure
        t = base_time + timedelta(hours=15)
        changes.extend([
            ChangeEvent.create(
                category="service", component="mysql", change_type="stopped",
                details={"message": "MySQL service stopped", "reason": "manual stop"},
                severity="warning", timestamp=t
            ),
            ChangeEvent.create(
                category="service", component="webapp", change_type="error",
                details={"message": "Connection refused to MySQL on localhost:3306", "error": "ECONNREFUSED"},
                severity="error", timestamp=t + timedelta(seconds=10)
            ),
            ChangeEvent.create(
                category="service", component="webapp", change_type="error",
                details={"message": "Database connection pool exhausted, all requests failing"},
                severity="critical", timestamp=t + timedelta(minutes=1)
            ),
        ])
        
        # Add some random normal changes
        components = ['nginx', 'apache', 'mysql', 'redis', 'app']
        for i in range(30):
            t = base_time + timedelta(hours=random.uniform(0, 24))
            comp = random.choice(components)
            changes.append(ChangeEvent.create(
                category=random.choice(["file", "service", "config"]),
                component=comp,
                change_type=random.choice(["modified", "started", "stopped"]),
                details={"message": f"Routine change for {comp}"},
                severity=random.choice(["info", "info", "info", "warning"]),
                timestamp=t
            ))
        
        # Sort by timestamp
        changes.sort(key=lambda c: c.timestamp)
        
        # Insert into database
        ids = self.database.insert_changes(changes)
        logger.info(f"Generated {len(ids)} demo changes")
        
        # Index in vector store
        self._index_changes(changes)
        
        # Save to file for future use
        self._save_demo_data(changes)
    
    def _save_demo_data(self, changes: list) -> None:
        """Save demo data to JSON file."""
        demo_file = self.config.project_root / 'data' / 'demo_logs.json'
        demo_file.parent.mkdir(parents=True, exist_ok=True)
        
        import json
        with open(demo_file, 'w') as f:
            json.dump({
                'description': 'Demo data for SystemStateRAG',
                'generated': datetime.now().isoformat(),
                'changes': [c.to_dict() for c in changes]
            }, f, indent=2)
        
        logger.info(f"Saved demo data to {demo_file}")
    
    def _index_changes(self, changes: list) -> None:
        """Index changes in the vector store."""
        if not changes:
            return
        
        try:
            # Generate embeddings
            texts = [c.to_embedding_text() for c in changes]
            embeddings = self.embedder.embed_texts(texts, show_progress=True)
            
            # Add to vector store
            self.vector_store.add_changes(changes, embeddings)
            
            # Mark as indexed in database
            ids = [c.id for c in changes if c.id]
            if ids:
                self.database.mark_indexed(ids)
            
            logger.info(f"Indexed {len(changes)} changes in vector store")
            
        except Exception as e:
            logger.error(f"Failed to index changes: {e}")
    
    def _background_indexing(self) -> None:
        """Background thread for indexing new changes."""
        while self._running:
            try:
                # Get unindexed changes
                changes = self.database.get_unindexed_changes(limit=50)
                
                if changes:
                    logger.debug(f"Indexing {len(changes)} new changes...")
                    self._index_changes(changes)
                
                # Wait before next check
                for _ in range(self.config.embedding_interval):
                    if not self._running:
                        break
                    time.sleep(1)
                    
            except Exception as e:
                logger.error(f"Background indexing error: {e}")
                time.sleep(60)
    
    def start(self, host: str = '0.0.0.0', port: int = 5000, debug: bool = False) -> None:
        """
        Start the application.
        
        Args:
            host: Host to bind to
            port: Port to bind to
            debug: Enable Flask debug mode
        """
        self._running = True
        
        # Start system monitor
        if self.monitor:
            self.monitor.start()
            logger.info("System monitoring started")
        
        # Start background indexing thread
        self._embedding_thread = threading.Thread(
            target=self._background_indexing,
            daemon=True
        )
        self._embedding_thread.start()
        logger.info("Background indexing started")
        
        # Create Flask app
        self.flask_app = create_app(
            database=self.database,
            vector_store=self.vector_store,
            embedder=self.embedder,
            reasoner=self.reasoner
        )
        
        # Start Flask
        logger.info(f"Starting web server on http://{host}:{port}")
        logger.info("Press Ctrl+C to stop")
        
        try:
            self.flask_app.run(
                host=host,
                port=port,
                debug=debug,
                use_reloader=False  # Disable reloader to avoid duplicate initialization
            )
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()
    
    def stop(self) -> None:
        """Stop the application."""
        logger.info("Shutting down...")
        self._running = False
        
        if self.monitor:
            self.monitor.stop()
        
        logger.info("Shutdown complete")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='SystemStateRAG - System Monitoring & AI Troubleshooting'
    )
    parser.add_argument(
        '--host', default='0.0.0.0',
        help='Host to bind to (default: 0.0.0.0)'
    )
    parser.add_argument(
        '--port', type=int, default=5000,
        help='Port to bind to (default: 5000)'
    )
    parser.add_argument(
        '--debug', action='store_true',
        help='Enable debug mode'
    )
    parser.add_argument(
        '--llm-model', default=None,
        help='LLM model to use (default: from .env)'
    )
    parser.add_argument(
        '--embedding-model', default=None,
        help='Embedding model to use (default: from .env)'
    )
    
    args = parser.parse_args()
    
    # Load configuration
    config = Config()
    
    # Override from command line
    if args.llm_model:
        import os
        os.environ['LLM_MODEL'] = args.llm_model
    if args.embedding_model:
        import os
        os.environ['EMBEDDING_MODEL'] = args.embedding_model
    
    # Create and start application
    app = SystemStateRAG(config)
    
    if not app.initialize():
        logger.error("Initialization failed. Exiting.")
        sys.exit(1)
    
    # Handle signals for graceful shutdown
    def signal_handler(sig, frame):
        logger.info("Received shutdown signal")
        app.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start the application
    app.start(
        host=args.host,
        port=args.port,
        debug=args.debug
    )


if __name__ == '__main__':
    main()
