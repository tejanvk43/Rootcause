"""
Flask routes for SystemStateRAG.
Defines API endpoints and page routes.
"""

import logging
from datetime import datetime
from typing import Optional

from flask import Flask, render_template, request, jsonify, current_app

from ..ai.retrieval import retrieve_relevant_changes, format_changes_for_llm
from ..ai.reasoning import get_current_system_state

logger = logging.getLogger(__name__)


def register_routes(app: Flask) -> None:
    """
    Register all routes with the Flask application.
    
    Args:
        app: Flask application instance
    """
    
    # ============== Page Routes ==============
    
    @app.route('/')
    def index():
        """Timeline view - main dashboard."""
        return render_template('index.html')
    
    @app.route('/chat')
    def chat():
        """Chat interface for AI troubleshooting."""
        return render_template('chat.html')
    
    # ============== API Routes ==============
    
    @app.route('/api/changes', methods=['GET'])
    def get_changes():
        """
        Get system changes with optional filters.
        
        Query params:
            category: Filter by category
            component: Filter by component
            since: Start timestamp (ISO format)
            until: End timestamp (ISO format)
            severity: Filter by severity
            limit: Max results (default 50)
            offset: Pagination offset
        """
        try:
            database = current_app.database
            if not database:
                return jsonify({'error': 'Database not initialized'}), 500
            
            # Parse query params
            category = request.args.get('category')
            component = request.args.get('component')
            since = request.args.get('since')
            until = request.args.get('until')
            severity = request.args.get('severity')
            limit = min(int(request.args.get('limit', 50)), 200)
            offset = int(request.args.get('offset', 0))
            
            changes = database.get_changes(
                category=category,
                component=component,
                since=since,
                until=until,
                severity=severity,
                limit=limit,
                offset=offset,
            )
            
            return jsonify({
                'changes': [c.to_dict() for c in changes],
                'count': len(changes),
                'offset': offset,
                'limit': limit,
            })
            
        except Exception as e:
            logger.error(f"Error getting changes: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/query', methods=['POST'])
    def query():
        """
        Run RAG query to answer a troubleshooting question.
        
        Request body:
            query: User's question
            category: Optional category filter
            component: Optional component filter
            top_k: Number of results to retrieve (default 5)
        """
        try:
            data = request.get_json()
            if not data or 'query' not in data:
                return jsonify({'error': 'Query is required'}), 400
            
            user_query = data['query']
            category = data.get('category')
            component = data.get('component')
            top_k = min(int(data.get('top_k', 3)), 10)  # Reduced from 5 to 3 for faster responses
            
            # Get components
            database = current_app.database
            vector_store = current_app.vector_store
            embedder = current_app.embedder
            reasoner = current_app.reasoner
            
            if not all([database, vector_store, embedder, reasoner]):
                return jsonify({'error': 'AI components not initialized'}), 500
            
            # Retrieve relevant changes
            retrieval_result = retrieve_relevant_changes(
                query=user_query,
                vector_store=vector_store,
                database=database,
                embedder=embedder,
                top_k=top_k,
                category=category,
                component=component,
            )
            
            # Get current system state
            current_state = get_current_system_state()
            
            # Format context for LLM
            context_text = format_changes_for_llm(
                retrieval_result.relevant_changes,
                retrieval_result.temporal_context
            )
            
            # Get LLM answer
            llm_result = reasoner.answer_question(
                query=user_query,
                relevant_changes=retrieval_result.relevant_changes,
                current_state=current_state,
                context_text=context_text,
            )
            
            # Handle failed LLM generation
            if not llm_result.get('success', False):
                error_msg = llm_result.get('error', 'Failed to generate response')
                return jsonify({
                    'error': error_msg,
                    'answer': f'Unable to generate an answer: {error_msg}',
                    'success': False,
                    'sources': [],
                    'confidence': 0.0,
                }), 200
            
            # Ensure answer is not None/empty
            answer = llm_result.get('answer') or 'No response generated. Please try rephrasing your question.'
            
            # Calculate confidence based on retrieval similarity
            confidence = 0.0
            if retrieval_result.relevant_changes:
                similarities = [c.get('similarity', 0) for c in retrieval_result.relevant_changes]
                confidence = sum(similarities) / len(similarities)
            
            return jsonify({
                'answer': answer,
                'success': llm_result.get('success', False),
                'sources': [
                    {
                        'timestamp': c.get('metadata', {}).get('timestamp'),
                        'component': c.get('metadata', {}).get('component'),
                        'type': c.get('metadata', {}).get('change_type'),
                        'similarity': c.get('similarity', 0),
                        'summary': c.get('document', '')[:200],
                    }
                    for c in retrieval_result.relevant_changes
                ],
                'confidence': confidence,
                'model': llm_result.get('model'),
                'total_changes': retrieval_result.total_in_db,
            })
            
        except Exception as e:
            logger.error(f"Error processing query: {e}", exc_info=True)
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/stats', methods=['GET'])
    def get_stats():
        """Get dashboard statistics."""
        try:
            database = current_app.database
            vector_store = current_app.vector_store
            reasoner = current_app.reasoner
            
            stats = {
                'timestamp': datetime.now().isoformat(),
                'database': {},
                'vector_store': {},
                'llm': {},
            }
            
            if database:
                db_stats = database.get_stats()
                stats['database'] = db_stats
            
            if vector_store:
                stats['vector_store'] = {
                    'document_count': vector_store.get_count(),
                }
            
            if reasoner:
                stats['llm'] = {
                    'model': reasoner.model_name,
                    'available': reasoner.check_ollama(),
                }
            
            # Get current system state summary
            current_state = get_current_system_state()
            stats['system'] = {
                'platform': current_state.get('platform'),
                'services_count': len(current_state.get('services', {})),
                'ports_count': len(current_state.get('ports', [])),
            }
            
            return jsonify(stats)
            
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/system-state', methods=['GET'])
    def get_system_state():
        """Get current system state."""
        try:
            state = get_current_system_state()
            return jsonify(state)
        except Exception as e:
            logger.error(f"Error getting system state: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/health', methods=['GET'])
    def health_check():
        """Health check endpoint."""
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
        })
    
    @app.route('/api/reindex', methods=['POST'])
    def force_reindex():
        """Force re-index unindexed changes to vector store."""
        try:
            database = current_app.database
            vector_store = current_app.vector_store
            
            if not database or not vector_store:
                return jsonify({'error': 'Components not initialized'}), 500
            
            # Get unindexed changes
            unindexed = database.get_unindexed_changes(limit=500)
            
            if not unindexed:
                return jsonify({
                    'success': True,
                    'message': 'All changes already indexed',
                    'indexed_count': 0,
                    'total_documents': vector_store.get_count()
                })
            
            # Index them
            ids = vector_store.add_changes(unindexed)
            
            # Mark as indexed in database
            for change in unindexed:
                if hasattr(change, 'id') and change.id:
                    database.mark_indexed([change.id])
            
            return jsonify({
                'success': True,
                'message': f'Indexed {len(ids)} new changes',
                'indexed_count': len(ids),
                'total_documents': vector_store.get_count()
            })
            
        except Exception as e:
            logger.error(f"Error during re-index: {e}")
            return jsonify({'error': str(e)}), 500
    
    # ============== Demo Scenarios ==============
    
    # Demo scenarios endpoint removed for production use
    
    logger.info("Routes registered")
