"""
Feedback Manager for collecting and processing user feedback on AI suggestions.
Integrates with RL agent to continuously improve recommendations.
"""

import logging
from typing import Dict, List, Optional
from datetime import datetime
import uuid
import json
from pathlib import Path

logger = logging.getLogger(__name__)


class FeedbackManager:
    """
    Manages the feedback loop between users and the RL agent.
    
    Collects feedback on:
    - Whether suggestions fixed the issue
    - Partial improvements
    - User corrections/better solutions
    """
    
    def __init__(self, rl_agent=None, storage_path: Path = None):
        """
        Initialize feedback manager.
        
        Args:
            rl_agent: RLTroubleshootingAgent instance
            storage_path: Path for persistent storage
        """
        self.rl_agent = rl_agent
        self.storage_path = storage_path or Path('data/feedback.json')
        
        # Pending feedback requests
        self.pending_feedback: Dict[str, Dict] = {}
        
        # Historical feedback
        self.feedback_history: List[Dict] = []
        
        # Load existing feedback
        self._load_feedback()
        
        logger.info("FeedbackManager initialized")
    
    def create_feedback_request(self, 
                               query: str,
                               suggestion: Dict,
                               state: Dict,
                               agent_response: Dict = None) -> str:
        """
        Create a feedback request for a suggestion.
        
        Returns a feedback_id that can be used to submit feedback.
        """
        feedback_id = str(uuid.uuid4())[:8]
        
        self.pending_feedback[feedback_id] = {
            'id': feedback_id,
            'query': query,
            'suggestion': suggestion,
            'state': state,
            'agent_response': agent_response,
            'created_at': datetime.now().isoformat(),
            'status': 'pending'
        }
        
        return feedback_id
    
    def submit_feedback(self, 
                       feedback_id: str,
                       worked: bool,
                       rating: Optional[int] = None,
                       improvement: Optional[float] = None,
                       user_comment: Optional[str] = None,
                       better_solution: Optional[str] = None) -> Dict:
        """
        Submit feedback for a suggestion.
        
        Args:
            feedback_id: ID from create_feedback_request
            worked: Whether the suggestion fixed the issue
            rating: 1-5 rating (optional)
            improvement: 0-1 scale of improvement (optional)
            user_comment: User's text feedback (optional)
            better_solution: User's alternative solution (optional)
        
        Returns:
            Status dict
        """
        if feedback_id not in self.pending_feedback:
            return {'error': 'Feedback ID not found'}
        
        request = self.pending_feedback[feedback_id]
        
        # Build feedback record
        feedback = {
            'id': feedback_id,
            'query': request['query'],
            'suggestion': request['suggestion'],
            'worked': worked,
            'rating': rating,
            'improvement': improvement,
            'user_comment': user_comment,
            'better_solution': better_solution,
            'submitted_at': datetime.now().isoformat()
        }
        
        # Update RL agent if available
        if self.rl_agent:
            action = self._extract_action(request['suggestion'])
            if action:
                self.rl_agent.record_feedback(
                    query_id=feedback_id,
                    action=action,
                    worked=worked,
                    state=request['state'],
                    improvement=improvement
                )
        
        # Store feedback
        self.feedback_history.append(feedback)
        self._save_feedback()
        
        # Mark as completed
        request['status'] = 'completed'
        del self.pending_feedback[feedback_id]
        
        # Calculate new model stats
        stats = self.rl_agent.get_model_stats() if self.rl_agent else {}
        
        return {
            'success': True,
            'feedback_id': feedback_id,
            'rl_updated': self.rl_agent is not None,
            'model_stats': stats,
            'message': "Thank you! Your feedback helps improve future suggestions."
        }
    
    def _extract_action(self, suggestion: Dict) -> Optional[str]:
        """Extract action type from a suggestion."""
        # Try different keys
        for key in ['action', 'fix_type', 'type', 'recommended_fix']:
            if key in suggestion and suggestion[key]:
                action = suggestion[key]
                # Normalize action name
                if isinstance(action, str):
                    return action.lower().replace(' ', '_').replace('-', '_')
        
        # Try to infer from suggestion text
        suggestion_text = str(suggestion).lower()
        
        action_keywords = {
            'restart': 'restart_service',
            'stop': 'stop_conflicting_service',
            'port': 'check_port_conflicts',
            'config': 'revert_config',
            'permission': 'check_permissions',
            'cache': 'clear_cache',
            'disk': 'check_disk_space',
            'memory': 'check_memory',
            'log': 'check_logs',
            'reboot': 'restart_system',
            'update': 'update_package',
            'rollback': 'rollback_package',
            'network': 'check_network',
            'firewall': 'check_firewall',
        }
        
        for keyword, action in action_keywords.items():
            if keyword in suggestion_text:
                return action
        
        return None
    
    def get_feedback_prompt(self, feedback_id: str) -> Dict:
        """Generate a feedback prompt for the user."""
        if feedback_id not in self.pending_feedback:
            return {'error': 'Feedback ID not found'}
        
        request = self.pending_feedback[feedback_id]
        
        return {
            'feedback_id': feedback_id,
            'question': "Did this suggestion help?",
            'options': [
                {'value': 'yes', 'label': '✓ Yes, it worked!', 'emoji': '👍'},
                {'value': 'partial', 'label': '~ Partially helped', 'emoji': '🤔'},
                {'value': 'no', 'label': '✗ Didn\'t work', 'emoji': '👎'},
            ],
            'follow_up': [
                {'if': 'yes', 'ask': 'Rate the suggestion (1-5 stars)'},
                {'if': 'partial', 'ask': 'What else was needed?'},
                {'if': 'no', 'ask': 'What actually fixed it?'},
            ],
            'original_query': request['query'],
            'suggestion_summary': self._summarize_suggestion(request['suggestion'])
        }
    
    def _summarize_suggestion(self, suggestion: Dict) -> str:
        """Create a brief summary of a suggestion."""
        if isinstance(suggestion, str):
            return suggestion[:100]
        
        # Try common keys
        for key in ['summary', 'recommendation', 'fix', 'action', 'message']:
            if key in suggestion:
                return str(suggestion[key])[:100]
        
        return str(suggestion)[:100]
    
    def get_pending_count(self) -> int:
        """Get count of pending feedback requests."""
        return len(self.pending_feedback)
    
    def get_feedback_stats(self) -> Dict:
        """Get statistics about collected feedback."""
        if not self.feedback_history:
            return {
                'total': 0,
                'worked': 0,
                'partial': 0,
                'failed': 0,
                'success_rate': 0
            }
        
        total = len(self.feedback_history)
        worked = sum(1 for f in self.feedback_history if f.get('worked'))
        partial = sum(1 for f in self.feedback_history 
                     if f.get('improvement', 0) > 0 and not f.get('worked'))
        failed = total - worked - partial
        
        return {
            'total': total,
            'worked': worked,
            'partial': partial,
            'failed': failed,
            'success_rate': worked / total if total > 0 else 0,
            'average_rating': sum(f.get('rating', 0) for f in self.feedback_history 
                                 if f.get('rating')) / max(1, sum(1 for f in self.feedback_history 
                                                                  if f.get('rating')))
        }
    
    def get_user_corrections(self) -> List[Dict]:
        """Get user-provided better solutions for learning."""
        corrections = []
        
        for feedback in self.feedback_history:
            if feedback.get('better_solution'):
                corrections.append({
                    'query': feedback.get('query'),
                    'original_suggestion': feedback.get('suggestion'),
                    'user_solution': feedback.get('better_solution'),
                    'submitted_at': feedback.get('submitted_at')
                })
        
        return corrections
    
    def _save_feedback(self):
        """Save feedback to disk."""
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                'feedback_history': self.feedback_history,
                'saved_at': datetime.now().isoformat()
            }
            
            with open(self.storage_path, 'w') as f:
                json.dump(data, f, indent=2)
            
        except Exception as e:
            logger.error(f"Failed to save feedback: {e}")
    
    def _load_feedback(self):
        """Load feedback from disk."""
        try:
            if self.storage_path.exists():
                with open(self.storage_path, 'r') as f:
                    data = json.load(f)
                
                self.feedback_history = data.get('feedback_history', [])
                logger.info(f"Loaded {len(self.feedback_history)} feedback records")
            
        except Exception as e:
            logger.error(f"Failed to load feedback: {e}")


class FeedbackUI:
    """Helper class to generate feedback UI components."""
    
    @staticmethod
    def generate_feedback_html(feedback_id: str) -> str:
        """Generate HTML for inline feedback collection."""
        return f"""
        <div class="feedback-widget" data-feedback-id="{feedback_id}">
            <p class="feedback-question">Did this help?</p>
            <div class="feedback-buttons">
                <button onclick="submitFeedback('{feedback_id}', true)" class="btn-success">
                    👍 Yes
                </button>
                <button onclick="submitFeedback('{feedback_id}', false, 0.5)" class="btn-partial">
                    🤔 Partially
                </button>
                <button onclick="submitFeedback('{feedback_id}', false)" class="btn-danger">
                    👎 No
                </button>
            </div>
        </div>
        """
    
    @staticmethod
    def generate_feedback_js() -> str:
        """Generate JavaScript for feedback submission."""
        return """
        async function submitFeedback(feedbackId, worked, improvement = null) {
            try {
                const response = await fetch('/api/feedback', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        feedback_id: feedbackId,
                        worked: worked,
                        improvement: improvement
                    })
                });
                
                const result = await response.json();
                
                if (result.success) {
                    const widget = document.querySelector(`[data-feedback-id="${feedbackId}"]`);
                    widget.innerHTML = '<p class="feedback-thanks">Thanks for your feedback! 🎉</p>';
                    
                    if (!worked) {
                        // Ask for better solution
                        widget.innerHTML += `
                            <div class="feedback-followup">
                                <input type="text" id="better-${feedbackId}" 
                                       placeholder="What worked instead?">
                                <button onclick="submitBetterSolution('${feedbackId}')">
                                    Submit
                                </button>
                            </div>
                        `;
                    }
                }
            } catch (error) {
                console.error('Feedback error:', error);
            }
        }
        
        async function submitBetterSolution(feedbackId) {
            const solution = document.getElementById(`better-${feedbackId}`).value;
            if (solution) {
                await fetch('/api/feedback/correction', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        feedback_id: feedbackId,
                        better_solution: solution
                    })
                });
            }
        }
        """
