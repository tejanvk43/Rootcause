"""
Flask application factory for SystemStateRAG.
Creates and configures the web application.
"""

import logging
from pathlib import Path
from typing import Optional, Dict, Any

from flask import Flask
from flask_cors import CORS

logger = logging.getLogger(__name__)


def create_app(
    config: Optional[Dict[str, Any]] = None,
    database=None,
    vector_store=None,
    embedder=None,
    reasoner=None,
) -> Flask:
    """
    Create and configure the Flask application.
    
    Args:
        config: Optional configuration dictionary
        database: Database instance
        vector_store: Vector store instance
        embedder: Embedder instance
        reasoner: Reasoner instance
        
    Returns:
        Configured Flask application
    """
    # Create Flask app
    app = Flask(
        __name__,
        template_folder=str(Path(__file__).parent / 'templates'),
        static_folder=str(Path(__file__).parent / 'static'),
    )
    
    # Default configuration
    app.config.update({
        'SECRET_KEY': 'systemstaterag-secret-key-change-in-production',
        'JSON_SORT_KEYS': False,
        'JSONIFY_PRETTYPRINT_REGULAR': True,
    })
    
    # Apply custom config
    if config:
        app.config.update(config)
    
    # Enable CORS
    CORS(app)
    
    # Store components in app context
    app.database = database
    app.vector_store = vector_store
    app.embedder = embedder
    app.reasoner = reasoner
    
    # Register routes
    from .routes import register_routes
    register_routes(app)
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return {'error': 'Not found'}, 404
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Internal error: {error}")
        return {'error': 'Internal server error'}, 500
    
    logger.info("Flask application created")
    
    return app
