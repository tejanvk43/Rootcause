"""
Reinforcement Learning Agent for self-improving troubleshooting.
Learns from user feedback on whether suggestions worked.
"""

import logging
import pickle
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
from datetime import datetime
import hashlib

logger = logging.getLogger(__name__)


class RLTroubleshootingAgent:
    """
    Reinforcement Learning agent that learns optimal fixes from feedback.
    
    Uses Q-Learning to learn state-action values:
    - State: System condition (error type, services, ports)
    - Action: Suggested fix
    - Reward: User feedback (+10 worked, -5 didn't work)
    
    Over time, learns which fixes work best for which situations.
    """
    
    # Predefined action space
    DEFAULT_ACTIONS = [
        'restart_service',
        'stop_conflicting_service',
        'check_port_conflicts',
        'revert_config',
        'check_permissions',
        'clear_cache',
        'check_disk_space',
        'check_memory',
        'check_logs',
        'restart_system',
        'update_package',
        'rollback_package',
        'check_network',
        'check_firewall',
        'check_dns',
    ]
    
    def __init__(self, 
                 model_path: Optional[Path] = None,
                 learning_rate: float = 0.1,
                 discount_factor: float = 0.9,
                 exploration_rate: float = 0.2):
        """
        Initialize the RL agent.
        
        Args:
            model_path: Path to save/load the Q-table
            learning_rate: Alpha - how much to update Q-values
            discount_factor: Gamma - importance of future rewards
            exploration_rate: Epsilon - probability of exploring
        """
        self.model_path = model_path or Path('data/rl_agent.pkl')
        self.alpha = learning_rate
        self.gamma = discount_factor
        self.epsilon = exploration_rate
        
        # Q-table: Q[state_hash][action] = expected reward
        self.q_table: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        
        # Experience replay buffer
        self.experiences: List[Dict] = []
        
        # Action statistics
        self.action_stats: Dict[str, Dict] = defaultdict(lambda: {
            'suggested': 0,
            'worked': 0,
            'failed': 0
        })
        
        # Load existing model if available
        self._load()
        
        logger.info(f"RLTroubleshootingAgent initialized (epsilon={self.epsilon})")
    
    def get_state_hash(self, state: Dict) -> str:
        """
        Convert state to a hashable string.
        
        State includes:
        - Error type/keywords
        - Running services
        - Port usage
        - Recent change types
        """
        # Extract key features
        features = []
        
        # Error type
        error = state.get('error', state.get('query', '')).lower()
        error_keywords = self._extract_error_keywords(error)
        features.append(f"err:{','.join(sorted(error_keywords))}")
        
        # Mentioned components
        components = state.get('components', [])
        if components:
            features.append(f"comp:{','.join(sorted(components[:3]))}")
        
        # Issue types
        issue_types = state.get('issue_types', [])
        if issue_types:
            features.append(f"type:{','.join(sorted(issue_types[:3]))}")
        
        # Recent change types
        recent_changes = state.get('recent_change_types', [])
        if recent_changes:
            features.append(f"changes:{','.join(sorted(set(recent_changes[:5])))}")
        
        # Hash the features for consistent key
        feature_str = '|'.join(features)
        return hashlib.md5(feature_str.encode()).hexdigest()[:16]
    
    def _extract_error_keywords(self, error: str) -> List[str]:
        """Extract relevant keywords from error message."""
        keywords = []
        
        keyword_map = {
            'start': ['start', 'boot', 'launch', 'initialize'],
            'stop': ['stop', 'crash', 'down', 'killed', 'terminated'],
            'connection': ['connect', 'connection', 'refused', 'timeout'],
            'permission': ['permission', 'denied', 'access', 'forbidden'],
            'port': ['port', 'bind', 'address', 'listen'],
            'config': ['config', 'configuration', 'syntax', 'parse'],
            'memory': ['memory', 'oom', 'heap', 'allocation'],
            'disk': ['disk', 'space', 'full', 'storage'],
            'network': ['network', 'dns', 'resolve', 'unreachable'],
            'database': ['database', 'mysql', 'postgres', 'mongodb', 'redis'],
            'web': ['nginx', 'apache', 'http', 'web', '502', '503', '504'],
        }
        
        error_lower = error.lower()
        for category, terms in keyword_map.items():
            if any(term in error_lower for term in terms):
                keywords.append(category)
        
        return keywords if keywords else ['unknown']
    
    def suggest_action(self, state: Dict, 
                      available_actions: List[str] = None,
                      explore: bool = True) -> Tuple[str, float]:
        """
        Suggest an action for given state.
        
        Uses epsilon-greedy policy:
        - With probability epsilon: explore (try new action)
        - With probability 1-epsilon: exploit (best known action)
        
        Args:
            state: Current system state
            available_actions: Actions to choose from
            explore: Whether to allow exploration
        
        Returns:
            (action, confidence) tuple
        """
        import random
        
        state_hash = self.get_state_hash(state)
        actions = available_actions or self.DEFAULT_ACTIONS
        
        # Get Q-values for this state
        q_values = self.q_table[state_hash]
        
        # Exploration: try random action
        if explore and random.random() < self.epsilon:
            action = random.choice(actions)
            confidence = 0.3  # Low confidence for exploration
            logger.debug(f"Exploring: {action}")
            return action, confidence
        
        # Exploitation: choose best action
        if not q_values:
            # Never seen this state, use heuristics
            action = self._heuristic_action(state, actions)
            confidence = 0.4
        else:
            # Filter to available actions
            available_q = {a: q_values.get(a, 0) for a in actions}
            action = max(available_q, key=available_q.get)
            
            # Calculate confidence from Q-value
            q_val = available_q[action]
            confidence = min(0.95, max(0.3, 0.5 + q_val / 20))
        
        return action, confidence
    
    def _heuristic_action(self, state: Dict, actions: List[str]) -> str:
        """Choose action based on heuristics when no Q-values exist."""
        import random
        
        error_keywords = self._extract_error_keywords(
            state.get('error', state.get('query', ''))
        )
        
        # Map error types to likely fixes
        heuristic_map = {
            'start': ['restart_service', 'check_logs', 'check_port_conflicts'],
            'stop': ['check_logs', 'check_memory', 'restart_service'],
            'connection': ['check_network', 'check_firewall', 'check_port_conflicts'],
            'permission': ['check_permissions', 'check_logs'],
            'port': ['stop_conflicting_service', 'check_port_conflicts'],
            'config': ['revert_config', 'check_logs'],
            'memory': ['check_memory', 'restart_service', 'clear_cache'],
            'disk': ['check_disk_space', 'clear_cache'],
            'network': ['check_network', 'check_dns', 'check_firewall'],
            'database': ['restart_service', 'check_logs', 'check_disk_space'],
            'web': ['check_port_conflicts', 'restart_service', 'revert_config'],
        }
        
        # Find applicable actions
        applicable = []
        for keyword in error_keywords:
            applicable.extend(heuristic_map.get(keyword, []))
        
        # Filter to available actions
        applicable = [a for a in applicable if a in actions]
        
        if applicable:
            return applicable[0]
        return random.choice(actions)
    
    def update(self, state: Dict, action: str, 
              reward: float, next_state: Optional[Dict] = None):
        """
        Update Q-table based on feedback.
        
        Q-learning update rule:
        Q(s,a) ← Q(s,a) + α[r + γ max Q(s',a') - Q(s,a)]
        
        Args:
            state: State where action was taken
            action: Action that was taken
            reward: Reward received (+10 worked, -5 failed)
            next_state: Resulting state (optional)
        """
        state_hash = self.get_state_hash(state)
        
        # Current Q-value
        current_q = self.q_table[state_hash][action]
        
        # Max Q-value for next state (if provided)
        max_next_q = 0
        if next_state:
            next_hash = self.get_state_hash(next_state)
            next_q_values = self.q_table[next_hash]
            max_next_q = max(next_q_values.values()) if next_q_values else 0
        
        # Q-learning update
        new_q = current_q + self.alpha * (
            reward + self.gamma * max_next_q - current_q
        )
        
        self.q_table[state_hash][action] = new_q
        
        # Update statistics
        self.action_stats[action]['suggested'] += 1
        if reward > 0:
            self.action_stats[action]['worked'] += 1
        else:
            self.action_stats[action]['failed'] += 1
        
        # Store experience
        self.experiences.append({
            'state_hash': state_hash,
            'action': action,
            'reward': reward,
            'timestamp': datetime.now().isoformat()
        })
        
        # Save periodically
        if len(self.experiences) % 10 == 0:
            self._save()
        
        logger.info(f"Updated Q[{state_hash[:8]}][{action}]: {current_q:.2f} → {new_q:.2f}")
    
    def record_feedback(self, query_id: str, action: str, 
                       worked: bool, state: Dict,
                       improvement: float = None):
        """
        Record user feedback on a suggestion.
        
        Args:
            query_id: ID of the original query
            action: Action that was suggested
            worked: Whether the fix worked
            state: State when suggestion was made
            improvement: 0-1 scale of how much it helped (optional)
        """
        # Calculate reward
        if worked:
            reward = 10
        elif improvement and improvement > 0.5:
            reward = 5
        elif improvement and improvement > 0:
            reward = 0
        else:
            reward = -5
        
        # Update Q-table
        self.update(state, action, reward)
        
        return {'recorded': True, 'reward': reward}
    
    def get_action_stats(self) -> Dict:
        """Get statistics about action effectiveness."""
        stats = {}
        
        for action, data in self.action_stats.items():
            total = data['worked'] + data['failed']
            if total > 0:
                success_rate = data['worked'] / total
            else:
                success_rate = 0
            
            stats[action] = {
                'suggested': data['suggested'],
                'worked': data['worked'],
                'failed': data['failed'],
                'success_rate': success_rate
            }
        
        # Sort by success rate
        return dict(sorted(stats.items(), 
                          key=lambda x: x[1]['success_rate'], 
                          reverse=True))
    
    def get_best_actions(self, state: Dict, top_k: int = 3) -> List[Dict]:
        """Get top-k best actions for a state with explanations."""
        state_hash = self.get_state_hash(state)
        q_values = self.q_table[state_hash]
        
        results = []
        
        for action in self.DEFAULT_ACTIONS:
            q_val = q_values.get(action, 0)
            stats = self.action_stats.get(action, {})
            
            results.append({
                'action': action,
                'q_value': q_val,
                'confidence': min(0.95, max(0.1, 0.5 + q_val / 20)),
                'times_suggested': stats.get('suggested', 0),
                'success_rate': stats.get('worked', 0) / max(1, stats.get('suggested', 1))
            })
        
        # Sort by Q-value
        results.sort(key=lambda x: x['q_value'], reverse=True)
        
        return results[:top_k]
    
    def explain_suggestion(self, state: Dict, action: str) -> str:
        """Generate explanation for why this action was suggested."""
        state_hash = self.get_state_hash(state)
        q_values = self.q_table[state_hash]
        
        q_val = q_values.get(action, 0)
        stats = self.action_stats.get(action, {})
        
        # Build explanation
        lines = []
        
        # Confidence
        confidence = min(95, max(10, int(50 + q_val * 5)))
        lines.append(f"**Confidence: {confidence}%**")
        
        # Historical performance
        total = stats.get('suggested', 0)
        if total > 0:
            success_rate = stats.get('worked', 0) / total * 100
            lines.append(f"Historical success rate: {success_rate:.0f}% ({total} cases)")
        else:
            lines.append("No historical data (exploring new solution)")
        
        # Compare to alternatives
        other_actions = [
            (a, q_values.get(a, 0)) 
            for a in self.DEFAULT_ACTIONS 
            if a != action
        ]
        other_actions.sort(key=lambda x: x[1], reverse=True)
        
        if other_actions[:2]:
            lines.append("\nAlternatives considered:")
            for alt_action, alt_q in other_actions[:2]:
                alt_conf = min(95, max(10, int(50 + alt_q * 5)))
                lines.append(f"  • {alt_action.replace('_', ' ')}: {alt_conf}%")
        
        lines.append(f"\n_Based on {len(self.experiences)} learning experiences_")
        
        return '\n'.join(lines)
    
    def decay_exploration(self, min_epsilon: float = 0.05):
        """Reduce exploration rate over time."""
        self.epsilon = max(min_epsilon, self.epsilon * 0.995)
        logger.debug(f"Exploration rate: {self.epsilon:.3f}")
    
    def _save(self):
        """Save Q-table and stats to disk."""
        try:
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                'q_table': dict(self.q_table),
                'action_stats': dict(self.action_stats),
                'experiences_count': len(self.experiences),
                'epsilon': self.epsilon,
                'saved_at': datetime.now().isoformat()
            }
            
            with open(self.model_path, 'wb') as f:
                pickle.dump(data, f)
            
            logger.debug(f"Saved RL model to {self.model_path}")
            
        except Exception as e:
            logger.error(f"Failed to save RL model: {e}")
    
    def _load(self):
        """Load Q-table and stats from disk."""
        try:
            if self.model_path.exists():
                with open(self.model_path, 'rb') as f:
                    data = pickle.load(f)
                
                # Restore Q-table
                self.q_table = defaultdict(
                    lambda: defaultdict(float),
                    {k: defaultdict(float, v) for k, v in data.get('q_table', {}).items()}
                )
                
                # Restore stats
                self.action_stats = defaultdict(
                    lambda: {'suggested': 0, 'worked': 0, 'failed': 0},
                    data.get('action_stats', {})
                )
                
                self.epsilon = data.get('epsilon', self.epsilon)
                
                logger.info(f"Loaded RL model from {self.model_path} "
                           f"({data.get('experiences_count', 0)} experiences)")
            else:
                logger.info("No existing RL model found, starting fresh")
                
        except Exception as e:
            logger.error(f"Failed to load RL model: {e}")
    
    def get_model_stats(self) -> Dict:
        """Get overall model statistics."""
        total_states = len(self.q_table)
        total_experiences = len(self.experiences)
        
        # Calculate average Q-values
        all_q_values = []
        for state_q in self.q_table.values():
            all_q_values.extend(state_q.values())
        
        avg_q = sum(all_q_values) / len(all_q_values) if all_q_values else 0
        
        # Best performing actions
        action_stats = self.get_action_stats()
        top_actions = list(action_stats.items())[:3]
        
        return {
            'total_states': total_states,
            'total_experiences': total_experiences,
            'exploration_rate': self.epsilon,
            'average_q_value': avg_q,
            'top_actions': [
                {'action': a, 'success_rate': s['success_rate']}
                for a, s in top_actions
            ]
        }
