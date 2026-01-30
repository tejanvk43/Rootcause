"""
Causal Graph Engine for root cause analysis.
Goes beyond RAG by understanding dependencies and causality.
"""

import logging
import json
from typing import List, Dict, Tuple, Optional, Set
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict

logger = logging.getLogger(__name__)


@dataclass
class CausalEdge:
    """Edge in causal graph representing dependency/causation"""
    source: str
    target: str
    edge_type: str  # 'depends_on', 'triggers', 'conflicts_with', 'uses'
    strength: float = 0.5  # 0-1 confidence
    evidence: List[str] = field(default_factory=list)


class CausalGraphEngine:
    """
    Build and reason over causal dependency graphs.
    
    Goes beyond RAG by understanding:
    - Dependencies (nginx depends on port 80)
    - Conflicts (Apache conflicts with Nginx on port 80)
    - Triggers (config change triggers restart)
    - Temporal sequences (what caused what)
    """
    
    # Known dependency patterns
    STATIC_DEPENDENCIES = {
        # Service -> Config file dependencies
        ('nginx', 'nginx.conf'): ('depends_on', 1.0),
        ('nginx', '/etc/nginx/nginx.conf'): ('depends_on', 1.0),
        ('apache2', 'apache2.conf'): ('depends_on', 1.0),
        ('httpd', 'httpd.conf'): ('depends_on', 1.0),
        ('mysql', 'my.cnf'): ('depends_on', 1.0),
        ('postgresql', 'postgresql.conf'): ('depends_on', 1.0),
        ('sshd', 'sshd_config'): ('depends_on', 1.0),
        
        # Service -> Port dependencies
        ('nginx', 'port_80'): ('uses', 0.9),
        ('nginx', 'port_443'): ('uses', 0.9),
        ('apache2', 'port_80'): ('uses', 0.85),
        ('httpd', 'port_80'): ('uses', 0.85),
        ('mysql', 'port_3306'): ('uses', 0.95),
        ('postgresql', 'port_5432'): ('uses', 0.95),
        ('redis', 'port_6379'): ('uses', 0.95),
        ('mongodb', 'port_27017'): ('uses', 0.95),
        ('sshd', 'port_22'): ('uses', 0.95),
        
        # Service -> Service dependencies
        ('webapp', 'nginx'): ('depends_on', 0.8),
        ('webapp', 'mysql'): ('depends_on', 0.85),
        ('webapp', 'redis'): ('depends_on', 0.7),
        ('api', 'postgresql'): ('depends_on', 0.85),
        
        # Conflicts
        ('nginx', 'apache2'): ('conflicts_on_port', 0.95),
        ('httpd', 'nginx'): ('conflicts_on_port', 0.95),
    }
    
    # Component categories for inference
    COMPONENT_CATEGORIES = {
        'web_server': ['nginx', 'apache2', 'httpd', 'iis'],
        'database': ['mysql', 'postgresql', 'mongodb', 'redis', 'sqlserver'],
        'application': ['webapp', 'api', 'node', 'python', 'java'],
        'system': ['systemd', 'cron', 'sshd', 'firewall'],
    }
    
    def __init__(self, database=None):
        self.database = database
        self.nodes: Set[str] = set()
        self.edges: Dict[Tuple[str, str], CausalEdge] = {}
        self.learned_patterns: Dict[str, float] = defaultdict(float)
        
        self._build_static_graph()
        logger.info("CausalGraphEngine initialized")
    
    def _build_static_graph(self):
        """Build graph from known static dependencies."""
        for (source, target), (edge_type, strength) in self.STATIC_DEPENDENCIES.items():
            self.add_edge(source, target, edge_type, strength)
    
    def add_edge(self, source: str, target: str, 
                 edge_type: str, strength: float = 0.5,
                 evidence: List[str] = None):
        """Add or update an edge in the graph."""
        self.nodes.add(source)
        self.nodes.add(target)
        
        key = (source, target)
        if key in self.edges:
            # Update existing edge
            existing = self.edges[key]
            existing.strength = max(existing.strength, strength)
            if evidence:
                existing.evidence.extend(evidence)
        else:
            self.edges[key] = CausalEdge(
                source=source,
                target=target,
                edge_type=edge_type,
                strength=strength,
                evidence=evidence or []
            )
    
    def get_neighbors(self, node: str, direction: str = 'both') -> List[Tuple[str, CausalEdge]]:
        """Get neighboring nodes and edges."""
        neighbors = []
        
        for (source, target), edge in self.edges.items():
            if direction in ('out', 'both') and source == node:
                neighbors.append((target, edge))
            if direction in ('in', 'both') and target == node:
                neighbors.append((source, edge))
        
        return neighbors
    
    def learn_from_changes(self, changes: List[Dict], time_window_seconds: int = 300):
        """
        Learn new dependencies from observed changes.
        
        Algorithm:
        1. Find temporal correlations (changes close in time)
        2. Infer causality (A before B → A may cause B)
        3. Add edges with confidence based on frequency
        """
        if len(changes) < 2:
            return
        
        # Sort by timestamp
        sorted_changes = sorted(changes, key=lambda x: x.get('timestamp', ''))
        
        for i in range(len(sorted_changes) - 1):
            curr = sorted_changes[i]
            
            # Look at changes within time window
            for j in range(i + 1, min(i + 5, len(sorted_changes))):
                next_change = sorted_changes[j]
                
                # Parse timestamps
                try:
                    t1 = datetime.fromisoformat(curr.get('timestamp', '').replace('Z', '+00:00'))
                    t2 = datetime.fromisoformat(next_change.get('timestamp', '').replace('Z', '+00:00'))
                    time_gap = (t2 - t1).total_seconds()
                except:
                    continue
                
                if time_gap > time_window_seconds:
                    break
                
                # Extract components
                source = self._normalize_component(curr.get('component', ''))
                target = self._normalize_component(next_change.get('component', ''))
                
                if source and target and source != target:
                    # Calculate confidence based on time gap
                    confidence = max(0.1, 1.0 - (time_gap / time_window_seconds))
                    
                    # Determine edge type
                    edge_type = self._infer_edge_type(curr, next_change)
                    
                    # Update learned patterns
                    pattern_key = f"{source}->{target}"
                    self.learned_patterns[pattern_key] += confidence
                    
                    # Add edge if pattern is strong enough
                    if self.learned_patterns[pattern_key] >= 0.5:
                        self.add_edge(
                            source, target, edge_type,
                            min(0.9, self.learned_patterns[pattern_key] / 2),
                            evidence=[curr.get('id', '')]
                        )
        
        logger.info(f"Learned {len(self.learned_patterns)} patterns from {len(changes)} changes")
    
    def _normalize_component(self, component: str) -> str:
        """Normalize component name for matching."""
        if not component:
            return ''
        
        # Lowercase and strip
        normalized = component.lower().strip()
        
        # Remove common suffixes
        for suffix in ['.service', '.exe', '.conf', '.cfg']:
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
        
        return normalized
    
    def _infer_edge_type(self, change1: Dict, change2: Dict) -> str:
        """Infer the type of causal relationship."""
        type1 = change1.get('change_type', '')
        type2 = change2.get('change_type', '')
        
        # Config change -> Service restart
        if 'config' in change1.get('category', '') and type2 in ('started', 'restarted'):
            return 'triggers'
        
        # Error -> Stop
        if type1 == 'error' and type2 == 'stopped':
            return 'causes'
        
        # Service start -> Another service affected
        if type1 in ('started', 'installed'):
            if type2 in ('error', 'stopped', 'failed'):
                return 'conflicts_with'
            return 'triggers'
        
        return 'correlates_with'
    
    def find_root_cause(self, symptom: str, 
                        recent_changes: List[Dict] = None,
                        max_depth: int = 5) -> Dict:
        """
        Find root cause of a problem using causal reasoning.
        
        Args:
            symptom: Component or error showing the problem
            recent_changes: Recent changes to consider
            max_depth: Maximum depth for causal chain search
        
        Returns:
            {
                'root_cause': str,
                'causal_chain': List[str],
                'confidence': float,
                'evidence': List[Dict],
                'explanation': str
            }
        """
        symptom_normalized = self._normalize_component(symptom)
        
        # If we have recent changes, learn from them first
        if recent_changes:
            self.learn_from_changes(recent_changes)
        
        # Find all possible root causes by walking backwards
        candidates = []
        visited = set()
        
        def walk_back(node: str, chain: List[str], confidence: float, depth: int):
            if depth > max_depth or node in visited:
                return
            
            visited.add(node)
            
            # Get incoming edges (things that could cause this node)
            for other_node, edge in self.get_neighbors(node, direction='in'):
                if edge.edge_type in ('triggers', 'causes', 'depends_on', 'conflicts_with'):
                    new_confidence = confidence * edge.strength
                    new_chain = [other_node] + chain
                    
                    # Check if this node changed recently
                    evidence = self._find_recent_change(other_node, recent_changes)
                    
                    if evidence:
                        candidates.append({
                            'root_cause': other_node,
                            'causal_chain': new_chain,
                            'confidence': new_confidence,
                            'evidence': evidence,
                            'edge_type': edge.edge_type
                        })
                    
                    # Continue walking back
                    walk_back(other_node, new_chain, new_confidence, depth + 1)
        
        # Start from symptom
        walk_back(symptom_normalized, [symptom_normalized], 1.0, 0)
        
        # Also check for port conflicts directly
        port_conflict = self._check_port_conflicts(symptom_normalized, recent_changes)
        if port_conflict:
            candidates.append(port_conflict)
        
        # Sort by confidence and recency
        candidates.sort(key=lambda x: (
            x['confidence'],
            -self._get_change_age_hours(x.get('evidence'))
        ), reverse=True)
        
        if candidates:
            best = candidates[0]
            best['explanation'] = self._generate_explanation(best)
            best['all_candidates'] = candidates[:3]  # Top 3 alternatives
            return best
        
        return {
            'root_cause': None,
            'causal_chain': [symptom_normalized],
            'confidence': 0.0,
            'explanation': f"No causal chain found for '{symptom}'. Manual investigation required."
        }
    
    def _find_recent_change(self, component: str, 
                           recent_changes: List[Dict]) -> Optional[Dict]:
        """Find if a component changed recently."""
        if not recent_changes:
            return None
        
        component_lower = component.lower()
        
        for change in recent_changes:
            change_component = change.get('component', '').lower()
            if component_lower in change_component or change_component in component_lower:
                return change
            
            # Check in details
            details = change.get('details', {})
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except:
                    details = {}
            
            details_str = str(details).lower()
            if component_lower in details_str:
                return change
        
        return None
    
    def _check_port_conflicts(self, component: str, 
                              recent_changes: List[Dict]) -> Optional[Dict]:
        """Check for port conflicts that might affect this component."""
        if not recent_changes:
            return None
        
        # Find what port this component uses
        component_ports = []
        for (source, target), (edge_type, _) in self.STATIC_DEPENDENCIES.items():
            if source == component and edge_type == 'uses' and target.startswith('port_'):
                component_ports.append(target)
        
        if not component_ports:
            return None
        
        # Find services that started recently and use the same port
        for change in recent_changes:
            if change.get('change_type') in ('started', 'installed'):
                other_component = self._normalize_component(change.get('component', ''))
                
                for (source, target), (edge_type, _) in self.STATIC_DEPENDENCIES.items():
                    if source == other_component and target in component_ports:
                        return {
                            'root_cause': other_component,
                            'causal_chain': [other_component, target, component],
                            'confidence': 0.9,
                            'evidence': change,
                            'edge_type': 'port_conflict',
                            'port': target
                        }
        
        return None
    
    def _get_change_age_hours(self, change: Optional[Dict]) -> float:
        """Get age of change in hours."""
        if not change:
            return 9999
        
        try:
            timestamp = change.get('timestamp', '')
            change_time = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            age = datetime.now(change_time.tzinfo) - change_time
            return age.total_seconds() / 3600
        except:
            return 9999
    
    def _generate_explanation(self, analysis: Dict) -> str:
        """Generate human-readable explanation."""
        root = analysis.get('root_cause', 'Unknown')
        chain = analysis.get('causal_chain', [])
        confidence = analysis.get('confidence', 0)
        edge_type = analysis.get('edge_type', '')
        
        explanation = f"**Root Cause Analysis**\n\n"
        explanation += f"The issue was most likely caused by: **{root}**\n\n"
        
        if len(chain) > 1:
            explanation += "**Causal Chain:**\n"
            for i, node in enumerate(chain):
                if i < len(chain) - 1:
                    explanation += f"{i+1}. {node} → "
                else:
                    explanation += f"{node} (symptom)\n"
        
        explanation += f"\n**Confidence:** {confidence:.0%}\n"
        
        if edge_type == 'port_conflict':
            port = analysis.get('port', 'unknown port')
            explanation += f"\n**Type:** Port conflict on {port}\n"
        
        return explanation
    
    def predict_impact(self, change: Dict) -> List[Dict]:
        """
        Predict what might break if this change is applied.
        
        Returns list of potentially impacted components.
        """
        component = self._normalize_component(change.get('component', ''))
        change_type = change.get('change_type', '')
        
        impacted = []
        visited = set()
        
        def walk_forward(node: str, depth: int):
            if depth > 3 or node in visited:
                return
            visited.add(node)
            
            for other_node, edge in self.get_neighbors(node, direction='out'):
                impact_type = 'unknown'
                
                if edge.edge_type == 'depends_on':
                    if change_type in ('stopped', 'removed', 'error'):
                        impact_type = 'will_fail'
                    else:
                        impact_type = 'may_need_restart'
                
                elif edge.edge_type == 'uses':
                    if change_type == 'started':
                        impact_type = 'may_conflict'
                    else:
                        impact_type = 'may_degrade'
                
                elif edge.edge_type == 'conflicts_with':
                    impact_type = 'will_conflict'
                
                impacted.append({
                    'component': other_node,
                    'impact': impact_type,
                    'confidence': edge.strength,
                    'reason': f"{node} {edge.edge_type} {other_node}"
                })
                
                walk_forward(other_node, depth + 1)
        
        walk_forward(component, 0)
        
        # Sort by confidence
        impacted.sort(key=lambda x: x['confidence'], reverse=True)
        return impacted
    
    def get_graph_stats(self) -> Dict:
        """Get statistics about the causal graph."""
        return {
            'nodes': len(self.nodes),
            'edges': len(self.edges),
            'learned_patterns': len(self.learned_patterns),
            'edge_types': list(set(e.edge_type for e in self.edges.values()))
        }
