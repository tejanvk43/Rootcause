"""
Production Orchestrator - Integrates all Phase 1-3 components.
Complete troubleshooting pipeline with auto-remediation.
"""

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
from pathlib import Path

from .multi_agent import OrchestratorAgent
from .rl_agent import RLTroubleshootingAgent
from .dynamic_causal_learning import DynamicCausalLearner
from .feedback_manager import FeedbackManager
from .auto_remediation import AutoRemediationEngine, RiskLevel
from .alert_system import AlertManager, AlertSeverity

logger = logging.getLogger(__name__)


class ProductionOrchestrator:
    """
    Complete production orchestrator that integrates all AI components.
    
    Pipeline:
    1. Receive query/event
    2. Alert system checks for anomalies
    3. Multi-agent diagnosis
    4. RL agent suggests actions
    5. Dynamic learning updates
    6. Auto-remediation (if approved)
    7. Feedback collection
    """
    
    def __init__(self, 
                 database=None,
                 platform: str = 'windows',
                 data_dir: Path = None):
        """
        Initialize the production orchestrator.
        
        Args:
            database: Database instance
            platform: 'windows' or 'linux'
            data_dir: Directory for data storage
        """
        self.database = database
        self.platform = platform
        self.data_dir = data_dir or Path('data')
        
        # Initialize all components
        logger.info("Initializing Production Orchestrator...")
        
        # Phase 1: Multi-Agent System
        self.multi_agent = OrchestratorAgent(database=database, platform=platform)
        
        # Phase 2: RL + Dynamic Learning
        self.rl_agent = RLTroubleshootingAgent(
            model_path=self.data_dir / 'rl_agent.pkl'
        )
        self.dynamic_learner = DynamicCausalLearner(
            causal_graph_engine=self.multi_agent.causal_graph
        )
        self.feedback_manager = FeedbackManager(
            rl_agent=self.rl_agent,
            storage_path=self.data_dir / 'feedback.json'
        )
        
        # Phase 3: Auto-Remediation + Alerts
        self.remediation_engine = AutoRemediationEngine(
            platform=platform,
            storage_path=self.data_dir / 'remediations.json',
            on_status_change=self._on_remediation_status_change
        )
        self.alert_manager = AlertManager(
            storage_path=self.data_dir / 'alerts.json',
            on_alert=self._on_new_alert,
            remediation_engine=self.remediation_engine
        )
        
        # Statistics
        self.stats = {
            'queries_processed': 0,
            'alerts_triggered': 0,
            'remediations_executed': 0,
            'feedback_received': 0,
            'last_query_time': None
        }
        
        logger.info("Production Orchestrator ready!")
    
    def process_query(self, 
                     query: str,
                     current_state: Dict = None,
                     auto_remediate: bool = False) -> Dict:
        """
        Process a user query through the complete pipeline.
        
        Args:
            query: User's troubleshooting query
            current_state: Current system state
            auto_remediate: Whether to auto-trigger remediation
        
        Returns:
            Complete analysis with diagnosis, recommendations, and actions
        """
        self.stats['queries_processed'] += 1
        self.stats['last_query_time'] = datetime.now().isoformat()
        
        logger.info(f"Processing query: {query[:100]}")
        
        # Get recent changes
        recent_changes = []
        if self.database:
            changes = self.database.get_changes(limit=50)
            recent_changes = [
                {
                    'id': getattr(c, 'id', None),
                    'timestamp': c.timestamp,
                    'category': c.category,
                    'component': c.component,
                    'change_type': c.change_type,
                    'details': c.details,
                    'severity': c.severity
                }
                for c in changes
            ]
        
        # Step 1: Multi-Agent Analysis
        multi_agent_result = self.multi_agent.solve(
            query=query,
            current_state=current_state or {},
            recent_changes=recent_changes
        )
        
        # Step 2: RL Agent Suggestion
        state = {
            'query': query,
            'components': multi_agent_result.get('stages', {}).get('diagnosis', {}).get('data', {}).get('mentioned_components', []),
            'issue_types': multi_agent_result.get('stages', {}).get('diagnosis', {}).get('data', {}).get('detected_types', [])
        }
        
        rl_action, rl_confidence = self.rl_agent.suggest_action(state)
        rl_explanation = self.rl_agent.explain_suggestion(state, rl_action)
        rl_alternatives = self.rl_agent.get_best_actions(state, top_k=3)
        
        # Step 3: Dynamic Learning
        self.dynamic_learner.observe_changes(recent_changes)
        predictions = self.dynamic_learner.predict_issues(recent_changes[-10:])
        
        # Step 4: Create feedback request
        feedback_id = self.feedback_manager.create_feedback_request(
            query=query,
            suggestion={
                'action': rl_action,
                'confidence': rl_confidence,
                'multi_agent_fix': multi_agent_result.get('recommended_fix')
            },
            state=state,
            agent_response=multi_agent_result
        )
        
        # Step 5: Prepare remediation if recommended fix exists
        remediation_info = None
        if multi_agent_result.get('recommended_fix') and auto_remediate:
            fix = multi_agent_result['recommended_fix']
            if fix.get('script'):
                action = self.remediation_engine.create_remediation(
                    name=f"Fix: {fix.get('root_cause', 'issue')}",
                    description=fix.get('explanation', ''),
                    script=fix['script'],
                    undo_script=fix.get('undo_script')
                )
                remediation_info = action.to_dict()
                self.stats['remediations_executed'] += 1
        
        # Build response
        response = {
            'success': True,
            'query': query,
            'timestamp': datetime.now().isoformat(),
            
            # Multi-Agent Analysis
            'multi_agent': {
                'success': multi_agent_result.get('success', False),
                'overall_confidence': multi_agent_result.get('overall_confidence', 0),
                'diagnosis': multi_agent_result.get('stages', {}).get('diagnosis', {}).get('data'),
                'root_cause': multi_agent_result.get('stages', {}).get('root_cause', {}).get('data'),
                'recommended_fix': multi_agent_result.get('recommended_fix'),
                'agents_used': multi_agent_result.get('stages', {}).keys(),
                'fallback_message': multi_agent_result.get('fallback_message'),
                'fallback_analysis': multi_agent_result.get('fallback_analysis')
            },
            
            # RL Recommendations
            'rl_suggestion': {
                'action': rl_action,
                'action_label': rl_action.replace('_', ' ').title(),
                'confidence': rl_confidence,
                'explanation': rl_explanation,
                'alternatives': rl_alternatives
            },
            
            # Predictions
            'predictions': predictions,
            
            # Learning Stats
            'learning': {
                'patterns_learned': self.dynamic_learner.get_learning_stats().get('patterns_learned', 0),
                'rl_experiences': self.rl_agent.get_model_stats().get('total_experiences', 0)
            },
            
            # Feedback
            'feedback_id': feedback_id,
            'feedback_prompt': 'Did this help solve your issue?',
            
            # Remediation
            'remediation': remediation_info,
            
            # Stats
            'processing_stats': {
                'total_queries': self.stats['queries_processed'],
                'changes_analyzed': len(recent_changes)
            }
        }
        
        return response
    
    def process_event(self, event: Dict) -> List[Dict]:
        """
        Process a system event (for monitoring).
        
        Args:
            event: System event from monitors
        
        Returns:
            List of triggered alerts
        """
        # Check alert rules
        triggered_alerts = self.alert_manager.check_condition(event)
        
        if triggered_alerts:
            self.stats['alerts_triggered'] += len(triggered_alerts)
            
            # Update dynamic learner
            self.dynamic_learner.observe_changes([event])
        
        return [a.to_dict() for a in triggered_alerts]
    
    def submit_feedback(self, feedback_id: str, worked: bool, 
                       improvement: float = None, comment: str = None) -> Dict:
        """Submit feedback on a suggestion."""
        self.stats['feedback_received'] += 1
        
        result = self.feedback_manager.submit_feedback(
            feedback_id=feedback_id,
            worked=worked,
            improvement=improvement,
            user_comment=comment
        )
        
        # Decay exploration rate over time
        self.rl_agent.decay_exploration()
        
        return result
    
    def approve_remediation(self, action_id: str, user: str = 'user') -> Dict:
        """Approve a pending remediation."""
        success = self.remediation_engine.approve(action_id, approved_by=user)
        
        if success:
            return {
                'success': True,
                'action_id': action_id,
                'message': 'Remediation approved and execution started'
            }
        else:
            return {
                'success': False,
                'action_id': action_id,
                'message': 'Failed to approve remediation'
            }
    
    def get_pending_remediations(self) -> List[Dict]:
        """Get remediations awaiting approval."""
        return self.remediation_engine.get_pending_actions()
    
    def get_active_alerts(self) -> List[Dict]:
        """Get all active alerts."""
        return self.alert_manager.get_active_alerts()
    
    def acknowledge_alert(self, alert_id: str, user: str = 'user') -> bool:
        """Acknowledge an alert."""
        return self.alert_manager.acknowledge(alert_id, user)
    
    def resolve_alert(self, alert_id: str) -> bool:
        """Resolve an alert."""
        return self.alert_manager.resolve(alert_id)
    
    def get_system_health(self) -> Dict:
        """Get overall system health status."""
        alert_stats = self.alert_manager.get_stats()
        remediation_stats = self.remediation_engine.get_stats()
        
        # Calculate health score
        active_criticals = alert_stats['by_severity'].get('critical', 0)
        active_errors = alert_stats['by_severity'].get('error', 0)
        failed_remediations = remediation_stats['by_status'].get('failed', 0)
        
        health_score = 100
        health_score -= active_criticals * 20
        health_score -= active_errors * 10
        health_score -= failed_remediations * 5
        health_score = max(0, min(100, health_score))
        
        if health_score >= 90:
            status = 'healthy'
            status_icon = '🟢'
        elif health_score >= 70:
            status = 'warning'
            status_icon = '🟡'
        elif health_score >= 50:
            status = 'degraded'
            status_icon = '🟠'
        else:
            status = 'critical'
            status_icon = '🔴'
        
        return {
            'health_score': health_score,
            'status': status,
            'status_icon': status_icon,
            'alerts': alert_stats,
            'remediations': remediation_stats,
            'learning': {
                'rl_model': self.rl_agent.get_model_stats(),
                'causal_patterns': self.dynamic_learner.get_learning_stats()
            },
            'stats': self.stats,
            'last_updated': datetime.now().isoformat()
        }
    
    def dry_run_remediation(self, action_id: str) -> Dict:
        """Perform a dry run of a remediation."""
        return self.remediation_engine.dry_run(action_id)
    
    def rollback_remediation(self, action_id: str) -> Dict:
        """Rollback a remediation."""
        return self.remediation_engine.rollback(action_id)
    
    def _on_new_alert(self, alert: Dict):
        """Callback when new alert is triggered."""
        logger.info(f"New alert: [{alert['severity']}] {alert['title']}")
    
    def _on_remediation_status_change(self, action: Dict):
        """Callback when remediation status changes."""
        logger.info(f"Remediation {action['id']}: {action['status']}")
    
    def get_full_stats(self) -> Dict:
        """Get complete statistics from all components."""
        return {
            'orchestrator': self.stats,
            'alerts': self.alert_manager.get_stats(),
            'remediations': self.remediation_engine.get_stats(),
            'rl_agent': self.rl_agent.get_model_stats(),
            'dynamic_learning': self.dynamic_learner.get_learning_stats(),
            'feedback': self.feedback_manager.get_feedback_stats(),
            'multi_agent': self.multi_agent.get_agent_summary(),
            'causal_graph': self.multi_agent.get_causal_graph_stats()
        }
