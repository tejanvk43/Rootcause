"""
Dynamic Causal Learning System.
Learns causal relationships from observed changes over time.
"""

import logging
from typing import Dict, List, Optional, Tuple, Set
from collections import defaultdict
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)


class DynamicCausalLearner:
    """
    Learns causal relationships dynamically from observed system changes.
    
    Uses temporal analysis to discover:
    - Which changes tend to precede failures
    - Which fixes tend to follow issues
    - Hidden dependencies between components
    """
    
    # Temporal windows for causality detection
    CAUSAL_WINDOW_SECONDS = 60  # Changes within 60s may be causally related
    
    def __init__(self, causal_graph_engine=None):
        """
        Initialize the dynamic learner.
        
        Args:
            causal_graph_engine: Existing CausalGraphEngine to enhance
        """
        self.causal_graph = causal_graph_engine
        
        # Learned patterns: pattern_key -> {count, confidence, examples}
        self.learned_patterns: Dict[str, Dict] = defaultdict(lambda: {
            'count': 0,
            'confidence': 0.0,
            'examples': [],
            'first_seen': None,
            'last_seen': None
        })
        
        # Change sequences for temporal analysis
        self.change_history: List[Dict] = []
        
        # Discovered dependencies: (source, target) -> strength
        self.discovered_edges: Dict[Tuple[str, str], float] = {}
        
        # Failure signatures: pattern_hash -> failure_info
        self.failure_signatures: Dict[str, Dict] = {}
        
        logger.info("DynamicCausalLearner initialized")
    
    def observe_changes(self, changes: List[Dict]):
        """
        Observe a batch of changes and update learned patterns.
        
        Args:
            changes: List of change records with timestamps
        """
        if not changes:
            return
        
        # Add to history
        self.change_history.extend(changes)
        
        # Keep history bounded (last 1000 changes)
        if len(self.change_history) > 1000:
            self.change_history = self.change_history[-1000:]
        
        # Analyze for patterns
        self._analyze_temporal_patterns(changes)
        self._discover_dependencies(changes)
        self._detect_failure_signatures(changes)
    
    def _analyze_temporal_patterns(self, changes: List[Dict]):
        """Analyze temporal patterns in changes."""
        for i, change in enumerate(changes):
            # Look for preceding changes within causal window
            change_time = self._parse_timestamp(change.get('timestamp'))
            if not change_time:
                continue
            
            preceding = []
            for other in changes[:i]:
                other_time = self._parse_timestamp(other.get('timestamp'))
                if other_time:
                    delta = (change_time - other_time).total_seconds()
                    if 0 < delta <= self.CAUSAL_WINDOW_SECONDS:
                        preceding.append(other)
            
            # Record patterns
            if preceding:
                self._record_pattern(preceding, change)
    
    def _parse_timestamp(self, ts) -> Optional[datetime]:
        """Parse various timestamp formats."""
        if isinstance(ts, datetime):
            return ts
        if isinstance(ts, str):
            try:
                return datetime.fromisoformat(ts.replace('Z', '+00:00'))
            except:
                pass
        return None
    
    def _record_pattern(self, preceding: List[Dict], effect: Dict):
        """Record a potential causal pattern."""
        # Create pattern key from change types
        cause_types = sorted(set(c.get('change_type', 'unknown') for c in preceding))
        effect_type = effect.get('change_type', 'unknown')
        
        pattern_key = f"{','.join(cause_types)}->{effect_type}"
        
        pattern = self.learned_patterns[pattern_key]
        pattern['count'] += 1
        pattern['last_seen'] = datetime.now().isoformat()
        
        if not pattern['first_seen']:
            pattern['first_seen'] = datetime.now().isoformat()
        
        # Store example (limit to 5)
        if len(pattern['examples']) < 5:
            pattern['examples'].append({
                'causes': [self._summarize_change(c) for c in preceding[:3]],
                'effect': self._summarize_change(effect)
            })
        
        # Update confidence based on frequency
        pattern['confidence'] = min(0.95, 0.3 + pattern['count'] * 0.05)
    
    def _summarize_change(self, change: Dict) -> Dict:
        """Create a summary of a change for storage."""
        return {
            'type': change.get('change_type'),
            'component': change.get('component'),
            'path': str(change.get('path', ''))[-50:] if change.get('path') else None
        }
    
    def _discover_dependencies(self, changes: List[Dict]):
        """Discover hidden dependencies from change patterns."""
        # Group changes by component
        by_component = defaultdict(list)
        for change in changes:
            component = change.get('component') or self._infer_component(change)
            if component:
                by_component[component].append(change)
        
        # Look for co-occurring changes
        components = list(by_component.keys())
        for i, comp1 in enumerate(components):
            for comp2 in components[i+1:]:
                # Check if changes co-occur
                times1 = [self._parse_timestamp(c.get('timestamp')) for c in by_component[comp1]]
                times2 = [self._parse_timestamp(c.get('timestamp')) for c in by_component[comp2]]
                
                times1 = [t for t in times1 if t]
                times2 = [t for t in times2 if t]
                
                co_occurrences = 0
                for t1 in times1:
                    for t2 in times2:
                        if abs((t1 - t2).total_seconds()) <= self.CAUSAL_WINDOW_SECONDS:
                            co_occurrences += 1
                
                if co_occurrences >= 2:
                    edge_key = (comp1, comp2)
                    current = self.discovered_edges.get(edge_key, 0)
                    self.discovered_edges[edge_key] = min(0.95, current + co_occurrences * 0.1)
                    
                    # Add to causal graph if available
                    if self.causal_graph and self.discovered_edges[edge_key] >= 0.5:
                        self.causal_graph.add_edge(
                            comp1, comp2, 
                            'discovered_dependency',
                            weight=self.discovered_edges[edge_key]
                        )
    
    def _infer_component(self, change: Dict) -> Optional[str]:
        """Infer component from change details."""
        path = str(change.get('path', ''))
        
        # Common component patterns
        patterns = {
            'nginx': ['nginx', 'sites-available', 'sites-enabled'],
            'apache': ['apache', 'httpd', 'www'],
            'mysql': ['mysql', 'mariadb'],
            'postgres': ['postgres', 'pgsql'],
            'docker': ['docker', 'container'],
            'systemd': ['systemd', 'service'],
            'network': ['network', 'netplan', 'interfaces'],
        }
        
        path_lower = path.lower()
        for component, keywords in patterns.items():
            if any(kw in path_lower for kw in keywords):
                return component
        
        return None
    
    def _detect_failure_signatures(self, changes: List[Dict]):
        """Detect patterns that indicate failures."""
        failure_keywords = [
            'error', 'fail', 'crash', 'down', 'stop',
            'killed', 'terminated', 'refused', 'denied'
        ]
        
        for change in changes:
            description = str(change).lower()
            
            # Check if this looks like a failure
            is_failure = any(kw in description for kw in failure_keywords)
            
            if is_failure:
                # Create failure signature
                sig_key = self._create_failure_signature(change)
                
                if sig_key not in self.failure_signatures:
                    self.failure_signatures[sig_key] = {
                        'count': 0,
                        'first_seen': datetime.now().isoformat(),
                        'component': change.get('component'),
                        'type': change.get('change_type'),
                        'preceding_patterns': []
                    }
                
                sig = self.failure_signatures[sig_key]
                sig['count'] += 1
                sig['last_seen'] = datetime.now().isoformat()
                
                # Record what preceded this failure
                change_time = self._parse_timestamp(change.get('timestamp'))
                if change_time:
                    preceding = [
                        c for c in self.change_history
                        if self._parse_timestamp(c.get('timestamp')) and
                        0 < (change_time - self._parse_timestamp(c.get('timestamp'))).total_seconds() <= 300
                    ]
                    if preceding and len(sig['preceding_patterns']) < 10:
                        sig['preceding_patterns'].append([
                            self._summarize_change(c) for c in preceding[:5]
                        ])
    
    def _create_failure_signature(self, change: Dict) -> str:
        """Create a signature key for a failure type."""
        component = change.get('component', 'unknown')
        change_type = change.get('change_type', 'unknown')
        return f"{component}:{change_type}"
    
    def predict_issues(self, current_changes: List[Dict]) -> List[Dict]:
        """
        Predict potential issues based on current changes.
        
        Uses learned patterns to predict what might happen next.
        """
        predictions = []
        
        # Check if current changes match any failure-preceding patterns
        current_types = set(c.get('change_type', 'unknown') for c in current_changes)
        current_components = set(
            c.get('component') or self._infer_component(c) 
            for c in current_changes
        )
        current_components.discard(None)
        
        for sig_key, sig_data in self.failure_signatures.items():
            if sig_data['count'] < 2:
                continue
            
            # Check if current changes match preceding patterns
            for preceding in sig_data['preceding_patterns']:
                match_score = 0
                for p in preceding:
                    if p.get('type') in current_types:
                        match_score += 0.3
                    if p.get('component') in current_components:
                        match_score += 0.4
                
                if match_score >= 0.5:
                    predictions.append({
                        'predicted_failure': sig_key,
                        'confidence': min(0.9, match_score * sig_data['count'] / 10),
                        'based_on': f"Seen {sig_data['count']} times",
                        'component': sig_data['component'],
                        'recommendation': f"Watch {sig_data['component']} for potential issues"
                    })
        
        # Deduplicate and sort by confidence
        seen = set()
        unique_predictions = []
        for p in sorted(predictions, key=lambda x: x['confidence'], reverse=True):
            if p['predicted_failure'] not in seen:
                seen.add(p['predicted_failure'])
                unique_predictions.append(p)
        
        return unique_predictions[:5]
    
    def get_root_cause_hypothesis(self, failure: Dict) -> List[Dict]:
        """
        Generate root cause hypotheses for a failure.
        
        Uses learned patterns to suggest likely causes.
        """
        hypotheses = []
        
        failure_type = failure.get('change_type', 'unknown')
        failure_component = failure.get('component')
        
        # Check learned patterns for likely causes
        for pattern_key, pattern_data in self.learned_patterns.items():
            if pattern_data['count'] < 2:
                continue
            
            causes, effect = pattern_key.split('->')
            
            if failure_type in effect:
                hypotheses.append({
                    'likely_cause': causes.split(','),
                    'confidence': pattern_data['confidence'],
                    'observed_count': pattern_data['count'],
                    'example': pattern_data['examples'][0] if pattern_data['examples'] else None
                })
        
        # Check discovered dependencies
        if failure_component:
            for (src, tgt), strength in self.discovered_edges.items():
                if tgt == failure_component and strength >= 0.3:
                    hypotheses.append({
                        'likely_cause': [f"Change in {src}"],
                        'confidence': strength * 0.8,
                        'relationship': 'discovered_dependency',
                        'note': f"{src} affects {tgt} (learned from observations)"
                    })
        
        # Sort by confidence
        return sorted(hypotheses, key=lambda x: x['confidence'], reverse=True)[:5]
    
    def get_learning_stats(self) -> Dict:
        """Get statistics about what has been learned."""
        return {
            'patterns_learned': len([p for p in self.learned_patterns.values() if p['count'] >= 2]),
            'total_observations': sum(p['count'] for p in self.learned_patterns.values()),
            'discovered_dependencies': len([e for e in self.discovered_edges.values() if e >= 0.5]),
            'failure_signatures': len(self.failure_signatures),
            'change_history_size': len(self.change_history),
            'top_patterns': [
                {'pattern': k, 'count': v['count'], 'confidence': v['confidence']}
                for k, v in sorted(
                    self.learned_patterns.items(),
                    key=lambda x: x[1]['count'],
                    reverse=True
                )[:5]
            ]
        }
    
    def export_learned_model(self) -> Dict:
        """Export learned model for persistence."""
        return {
            'patterns': dict(self.learned_patterns),
            'discovered_edges': {f"{k[0]}|{k[1]}": v for k, v in self.discovered_edges.items()},
            'failure_signatures': self.failure_signatures,
            'exported_at': datetime.now().isoformat()
        }
    
    def import_learned_model(self, data: Dict):
        """Import previously learned model."""
        # Restore patterns
        for key, value in data.get('patterns', {}).items():
            self.learned_patterns[key] = value
        
        # Restore edges
        for key, value in data.get('discovered_edges', {}).items():
            parts = key.split('|')
            if len(parts) == 2:
                self.discovered_edges[(parts[0], parts[1])] = value
        
        # Restore failure signatures
        self.failure_signatures.update(data.get('failure_signatures', {}))
        
        logger.info(f"Imported model: {len(self.learned_patterns)} patterns, "
                   f"{len(self.discovered_edges)} edges")
