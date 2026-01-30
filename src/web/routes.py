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
    
    @app.route('/api/current-state', methods=['GET'])
    def get_current_state():
        """
        Get current system state in JSON format.
        
        Returns:
            Current system state with all metrics
        """
        try:
            from ..utils.system_state_capture import SystemStateCapture
            
            capture = SystemStateCapture()
            state = capture.get_current_state(save_to_file=True)
            
            return jsonify({
                'success': True,
                'state': state,
                'file_location': str(capture.state_file)
            })
            
        except Exception as e:
            logger.error(f"Error getting current state: {e}")
            return jsonify({'error': str(e)}), 500
    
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
        Simple RAG query with current state prioritization.
        
        Request body:
            query: User's question
            use_history: Whether to include historical changes (default: true)
            category: Optional category filter
            component: Optional component filter
            top_k: Number of historical results (default 3)
        """
        try:
            from ..utils.system_state_capture import SystemStateCapture
            
            data = request.get_json()
            if not data or 'query' not in data:
                return jsonify({'error': 'Query is required'}), 400
            
            user_query = data['query']
            use_history = data.get('use_history', True)  # History is optional
            category = data.get('category')
            component = data.get('component')
            top_k = min(int(data.get('top_k', 3)), 10)
            
            # Get components
            database = current_app.database
            vector_store = current_app.vector_store
            embedder = current_app.embedder
            reasoner = current_app.reasoner
            
            if not all([database, vector_store, embedder, reasoner]):
                return jsonify({'error': 'AI components not initialized'}), 500
            
            # STEP 1: ALWAYS get current system state FIRST
            state_capture = SystemStateCapture()
            current_state_json = state_capture.get_current_state()
            current_state_text = state_capture.format_for_llm(current_state_json)
            
            # STEP 2: Build context starting with current state
            context_parts = [
                "# PRIORITY: Current System State (Real-time)",
                current_state_text,
                ""
            ]
            
            relevant_changes = []
            
            # STEP 3: OPTIONALLY retrieve historical changes
            if use_history:
                try:
                    retrieval_result = retrieve_relevant_changes(
                        query=user_query,
                        vector_store=vector_store,
                        database=database,
                        embedder=embedder,
                        top_k=top_k,
                        category=category,
                        component=component,
                    )
                    
                    relevant_changes = retrieval_result.relevant_changes
                    
                    if relevant_changes:
                        context_parts.append("# Historical Context (if relevant)")
                        history_text = format_changes_for_llm(
                            relevant_changes,
                            retrieval_result.temporal_context
                        )
                        context_parts.append(history_text)
                    
                except Exception as e:
                    logger.warning(f"Failed to retrieve history: {e}")
                    # Continue without history
            
            context_text = '\n'.join(context_parts)
            
            # STEP 4: Get LLM answer with prioritized context
            llm_result = reasoner.answer_question(
                query=user_query,
                relevant_changes=relevant_changes,
                current_state=current_state_json,
                context_text=context_text,
            )
            
            # Handle failed LLM generation
            if not llm_result.get('success', False):
                error_msg = llm_result.get('error', 'Failed to generate response')
                return jsonify({
                    'error': error_msg,
                    'answer': f'Unable to generate an answer: {error_msg}',
                    'success': False,
                    'current_state': current_state_json,
                    'sources': [],
                    'confidence': 0.0,
                    'used_history': False,
                }), 200
            
            # Ensure answer is not None/empty
            answer = llm_result.get('answer') or 'No response generated. Please try rephrasing your question.'
            
            # Calculate confidence based on retrieval similarity
            confidence = 0.5  # Base confidence from current state
            if relevant_changes:
                similarities = [c.get('similarity', 0) for c in relevant_changes]
                if similarities:
                    confidence = max(confidence, sum(similarities) / len(similarities))
            
            return jsonify({
                'answer': answer,
                'success': llm_result.get('success', False),
                'current_state': current_state_json,
                'used_history': use_history and len(relevant_changes) > 0,
                'sources': [
                    {
                        'timestamp': c.get('metadata', {}).get('timestamp'),
                        'component': c.get('metadata', {}).get('component'),
                        'type': c.get('metadata', {}).get('change_type'),
                        'similarity': c.get('similarity', 0),
                        'summary': c.get('document', '')[:200],
                    }
                    for c in relevant_changes
                ],
                'confidence': confidence,
                'model': llm_result.get('model'),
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
    
    @app.route('/api/diagnose', methods=['POST'])
    def diagnose_issue():
        """
        Multi-agent diagnosis endpoint.
        Uses Causal Graph + Fix Generation for advanced troubleshooting.
        """
        try:
            from ..ai.multi_agent import OrchestratorAgent
            
            data = request.get_json()
            if not data or 'query' not in data:
                return jsonify({'error': 'Query is required'}), 400
            
            user_query = data['query']
            
            # Get components
            database = current_app.database
            
            if not database:
                return jsonify({'error': 'Database not initialized'}), 500
            
            # Get recent changes for causal analysis
            recent_changes = database.get_changes(limit=50)
            recent_changes_dicts = [
                {
                    'id': c.id if hasattr(c, 'id') else None,
                    'timestamp': c.timestamp,
                    'category': c.category,
                    'component': c.component,
                    'change_type': c.change_type,
                    'details': c.details,
                    'severity': c.severity
                }
                for c in recent_changes
            ]
            
            # Get current system state
            current_state = get_current_system_state()
            
            # Detect platform
            platform = 'windows' if 'win' in current_state.get('platform', '').lower() else 'linux'
            
            # Initialize orchestrator
            orchestrator = OrchestratorAgent(database=database, platform=platform)
            
            # Run multi-agent analysis
            result = orchestrator.solve(
                query=user_query,
                current_state=current_state,
                recent_changes=recent_changes_dicts
            )
            
            # Format response
            response = {
                'success': result.get('success', False),
                'overall_confidence': result.get('overall_confidence', 0),
                'diagnosis': None,
                'root_cause': None,
                'recommended_fix': None,
                'agents_used': list(result.get('stages', {}).keys()),
                'causal_graph_stats': orchestrator.get_causal_graph_stats()
            }
            
            # Extract diagnosis
            if 'diagnosis' in result.get('stages', {}):
                diag = result['stages']['diagnosis']
                response['diagnosis'] = {
                    'issues': diag.get('data', {}).get('issues', []),
                    'detected_types': diag.get('data', {}).get('detected_types', []),
                    'components': diag.get('data', {}).get('mentioned_components', []),
                    'reasoning': diag.get('reasoning', '')
                }
            
            # Extract root cause
            if 'root_cause' in result.get('stages', {}):
                rc = result['stages']['root_cause']
                root_causes = rc.get('data', {}).get('root_causes', [])
                if root_causes:
                    response['root_cause'] = {
                        'primary': root_causes[0].get('root_cause'),
                        'causal_chain': root_causes[0].get('causal_chain', []),
                        'confidence': root_causes[0].get('confidence', 0),
                        'explanation': root_causes[0].get('explanation', ''),
                        'all_causes': root_causes
                    }
            
            # Extract recommended fix
            if result.get('recommended_fix'):
                fix = result['recommended_fix']
                response['recommended_fix'] = {
                    'explanation': fix.get('explanation', ''),
                    'script': fix.get('script', ''),
                    'undo_script': fix.get('undo_script', ''),
                    'safe': fix.get('safe', False),
                    'reversible': fix.get('reversible', False),
                    'formatted': fix.get('formatted', ''),
                    'validation_score': fix.get('validation', {}).get('score', 0)
                }
            
            return jsonify(response)
            
        except Exception as e:
            logger.error(f"Error in diagnose: {e}", exc_info=True)
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/causal-graph', methods=['GET'])
    def get_causal_graph():
        """Get causal graph statistics and edges."""
        try:
            from ..ai.multi_agent import OrchestratorAgent
            
            database = current_app.database
            orchestrator = OrchestratorAgent(database=database)
            
            stats = orchestrator.get_causal_graph_stats()
            
            # Get some edge samples
            edges_sample = []
            for (source, target), edge in list(orchestrator.causal_graph.edges.items())[:20]:
                edges_sample.append({
                    'source': source,
                    'target': target,
                    'type': edge.edge_type,
                    'strength': edge.strength
                })
            
            return jsonify({
                'stats': stats,
                'edges_sample': edges_sample
            })
            
        except Exception as e:
            logger.error(f"Error getting causal graph: {e}")
            return jsonify({'error': str(e)}), 500
    
    # ============== Phase 2: RL & Feedback ==============
    
    @app.route('/api/feedback', methods=['POST'])
    def submit_feedback():
        """Submit feedback on an AI suggestion."""
        try:
            from ..ai.rl_agent import RLTroubleshootingAgent
            from ..ai.feedback_manager import FeedbackManager
            from pathlib import Path
            
            data = request.get_json()
            if not data:
                return jsonify({'error': 'No data provided'}), 400
            
            feedback_id = data.get('feedback_id')
            worked = data.get('worked', False)
            improvement = data.get('improvement')
            rating = data.get('rating')
            comment = data.get('comment')
            better_solution = data.get('better_solution')
            
            # Initialize RL agent
            rl_agent = RLTroubleshootingAgent(model_path=Path('data/rl_agent.pkl'))
            feedback_manager = FeedbackManager(rl_agent=rl_agent)
            
            # If feedback_id provided, use existing request
            if feedback_id:
                result = feedback_manager.submit_feedback(
                    feedback_id=feedback_id,
                    worked=worked,
                    rating=rating,
                    improvement=improvement,
                    user_comment=comment,
                    better_solution=better_solution
                )
            else:
                # Direct feedback without prior request
                query = data.get('query', '')
                suggestion = data.get('suggestion', {})
                state = {'query': query}
                
                # Record directly to RL agent
                rl_agent.record_feedback(
                    query_id='direct',
                    action=suggestion.get('action', 'unknown'),
                    worked=worked,
                    state=state,
                    improvement=improvement
                )
                
                result = {
                    'success': True,
                    'message': 'Feedback recorded directly'
                }
            
            return jsonify(result)
            
        except Exception as e:
            logger.error(f"Error submitting feedback: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/rl-stats', methods=['GET'])
    def get_rl_stats():
        """Get RL agent learning statistics."""
        try:
            from ..ai.rl_agent import RLTroubleshootingAgent
            from pathlib import Path
            
            rl_agent = RLTroubleshootingAgent(model_path=Path('data/rl_agent.pkl'))
            
            model_stats = rl_agent.get_model_stats()
            action_stats = rl_agent.get_action_stats()
            
            return jsonify({
                'model': model_stats,
                'actions': action_stats
            })
            
        except Exception as e:
            logger.error(f"Error getting RL stats: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/rl-suggest', methods=['POST'])
    def rl_suggest():
        """Get RL-based action suggestion for an issue."""
        try:
            from ..ai.rl_agent import RLTroubleshootingAgent
            from ..ai.feedback_manager import FeedbackManager
            from pathlib import Path
            
            data = request.get_json()
            if not data or 'query' not in data:
                return jsonify({'error': 'Query is required'}), 400
            
            query = data['query']
            state = {
                'query': query,
                'components': data.get('components', []),
                'issue_types': data.get('issue_types', [])
            }
            
            # Get RL suggestion
            rl_agent = RLTroubleshootingAgent(model_path=Path('data/rl_agent.pkl'))
            action, confidence = rl_agent.suggest_action(state)
            
            # Get explanation
            explanation = rl_agent.explain_suggestion(state, action)
            
            # Get alternatives
            alternatives = rl_agent.get_best_actions(state, top_k=3)
            
            # Create feedback request
            feedback_manager = FeedbackManager(rl_agent=rl_agent)
            feedback_id = feedback_manager.create_feedback_request(
                query=query,
                suggestion={'action': action, 'confidence': confidence},
                state=state
            )
            
            return jsonify({
                'action': action,
                'action_label': action.replace('_', ' ').title(),
                'confidence': confidence,
                'explanation': explanation,
                'alternatives': alternatives,
                'feedback_id': feedback_id,
                'feedback_prompt': 'Did this suggestion help?'
            })
            
        except Exception as e:
            logger.error(f"Error in RL suggest: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/learn-from-changes', methods=['POST'])
    def learn_from_changes():
        """Trigger dynamic causal learning from recent changes."""
        try:
            from ..ai.dynamic_causal_learning import DynamicCausalLearner
            from ..ai.multi_agent import OrchestratorAgent
            
            database = current_app.database
            if not database:
                return jsonify({'error': 'Database not initialized'}), 500
            
            # Get recent changes
            changes = database.get_changes(limit=100)
            change_dicts = [c.to_dict() for c in changes]
            
            # Initialize learner with causal graph
            orchestrator = OrchestratorAgent(database=database)
            learner = DynamicCausalLearner(causal_graph_engine=orchestrator.causal_graph)
            
            # Observe and learn
            learner.observe_changes(change_dicts)
            
            # Get predictions
            predictions = learner.predict_issues(change_dicts[-10:])
            
            # Get learning stats
            stats = learner.get_learning_stats()
            
            return jsonify({
                'success': True,
                'changes_analyzed': len(change_dicts),
                'learning_stats': stats,
                'predictions': predictions
            })
            
        except Exception as e:
            logger.error(f"Error in dynamic learning: {e}")
            return jsonify({'error': str(e)}), 500
    
    # ============== Phase 3: Auto-Remediation & Alerts ==============
    
    @app.route('/api/production-query', methods=['POST'])
    def production_query():
        """Full production pipeline query using ProductionOrchestrator."""
        try:
            from ..ai.production_orchestrator import ProductionOrchestrator
            
            data = request.get_json()
            if not data or 'query' not in data:
                return jsonify({'error': 'Query is required'}), 400
            
            database = current_app.database
            platform = 'windows'  # TODO: detect from current_state
            
            orchestrator = ProductionOrchestrator(
                database=database,
                platform=platform
            )
            
            result = orchestrator.process_query(
                query=data['query'],
                current_state=data.get('current_state'),
                auto_remediate=data.get('auto_remediate', False)
            )
            
            return jsonify(result)
            
        except Exception as e:
            logger.error(f"Error in production query: {e}", exc_info=True)
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/system-health', methods=['GET'])
    def get_system_health():
        """Get overall system health status."""
        try:
            from ..ai.production_orchestrator import ProductionOrchestrator
            
            database = current_app.database
            orchestrator = ProductionOrchestrator(database=database)
            
            health = orchestrator.get_system_health()
            return jsonify(health)
            
        except Exception as e:
            logger.error(f"Error getting system health: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/alerts', methods=['GET'])
    def get_alerts():
        """Get active alerts."""
        try:
            from ..ai.alert_system import AlertManager
            
            manager = AlertManager()
            
            alert_type = request.args.get('type', 'active')
            
            if alert_type == 'active':
                alerts = manager.get_active_alerts()
            else:
                hours = int(request.args.get('hours', 24))
                alerts = manager.get_alert_history(hours=hours)
            
            return jsonify({
                'alerts': alerts,
                'stats': manager.get_stats()
            })
            
        except Exception as e:
            logger.error(f"Error getting alerts: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/alerts/<alert_id>/acknowledge', methods=['POST'])
    def acknowledge_alert(alert_id):
        """Acknowledge an alert."""
        try:
            from ..ai.alert_system import AlertManager
            
            data = request.get_json() or {}
            user = data.get('user', 'user')
            
            manager = AlertManager()
            success = manager.acknowledge(alert_id, user)
            
            return jsonify({'success': success, 'alert_id': alert_id})
            
        except Exception as e:
            logger.error(f"Error acknowledging alert: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/alerts/<alert_id>/resolve', methods=['POST'])
    def resolve_alert(alert_id):
        """Resolve an alert."""
        try:
            from ..ai.alert_system import AlertManager
            
            manager = AlertManager()
            success = manager.resolve(alert_id)
            
            return jsonify({'success': success, 'alert_id': alert_id})
            
        except Exception as e:
            logger.error(f"Error resolving alert: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/remediations', methods=['GET'])
    def get_remediations():
        """Get remediation actions."""
        try:
            from ..ai.auto_remediation import AutoRemediationEngine
            
            engine = AutoRemediationEngine()
            
            status = request.args.get('status', 'all')
            
            if status == 'pending':
                actions = engine.get_pending_actions()
            else:
                actions = engine.get_action_history(limit=50)
            
            return jsonify({
                'remediations': actions,
                'stats': engine.get_stats()
            })
            
        except Exception as e:
            logger.error(f"Error getting remediations: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/remediations/<action_id>/approve', methods=['POST'])
    def approve_remediation(action_id):
        """Approve a pending remediation."""
        try:
            from ..ai.auto_remediation import AutoRemediationEngine
            
            data = request.get_json() or {}
            user = data.get('user', 'user')
            
            engine = AutoRemediationEngine()
            success = engine.approve(action_id, approved_by=user)
            
            return jsonify({
                'success': success,
                'action_id': action_id,
                'message': 'Remediation approved and execution started' if success else 'Failed to approve'
            })
            
        except Exception as e:
            logger.error(f"Error approving remediation: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/remediations/<action_id>/reject', methods=['POST'])
    def reject_remediation(action_id):
        """Reject a pending remediation."""
        try:
            from ..ai.auto_remediation import AutoRemediationEngine
            
            data = request.get_json() or {}
            reason = data.get('reason', 'Rejected by user')
            
            engine = AutoRemediationEngine()
            success = engine.reject(action_id, reason)
            
            return jsonify({'success': success, 'action_id': action_id})
            
        except Exception as e:
            logger.error(f"Error rejecting remediation: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/remediations/<action_id>/dry-run', methods=['GET'])
    def dry_run_remediation(action_id):
        """Perform a dry run of a remediation."""
        try:
            from ..ai.auto_remediation import AutoRemediationEngine
            
            engine = AutoRemediationEngine()
            result = engine.dry_run(action_id)
            
            return jsonify(result)
            
        except Exception as e:
            logger.error(f"Error in dry run: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/remediations/<action_id>/rollback', methods=['POST'])
    def rollback_remediation(action_id):
        """Rollback a remediation."""
        try:
            from ..ai.auto_remediation import AutoRemediationEngine
            
            engine = AutoRemediationEngine()
            result = engine.rollback(action_id)
            
            return jsonify(result)
            
        except Exception as e:
            logger.error(f"Error in rollback: {e}")
            return jsonify({'error': str(e)}), 500
    
    @app.route('/api/full-stats', methods=['GET'])
    def get_full_stats():
        """Get complete statistics from all AI components."""
        try:
            from ..ai.production_orchestrator import ProductionOrchestrator
            
            database = current_app.database
            orchestrator = ProductionOrchestrator(database=database)
            
            stats = orchestrator.get_full_stats()
            return jsonify(stats)
            
        except Exception as e:
            logger.error(f"Error getting full stats: {e}")
            return jsonify({'error': str(e)}), 500
    
    logger.info("Routes registered")
