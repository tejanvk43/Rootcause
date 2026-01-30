"""
Multi-Agent System for troubleshooting.
Specialized agents collaborate to diagnose, analyze, and fix issues.
"""

import logging
from typing import Dict, List, Any, Optional
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .causal_graph import CausalGraphEngine
from .fix_generator import FixGenerator, FixScript

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result from an agent's processing."""
    agent_name: str
    success: bool
    data: Dict[str, Any]
    confidence: float
    reasoning: str


class BaseAgent(ABC):
    """Base class for all agents."""
    
    def __init__(self, name: str):
        self.name = name
    
    @abstractmethod
    def process(self, input_data: Dict) -> AgentResult:
        """Process input and return result."""
        pass


class DiagnosisAgent(BaseAgent):
    """
    Identifies what's broken.
    
    Analyzes current system state and recent changes to find:
    - Services that are down
    - Port conflicts
    - Configuration errors
    - Performance issues
    """
    
    def __init__(self):
        super().__init__("Diagnosis Agent")
    
    def process(self, input_data: Dict) -> AgentResult:
        """
        Diagnose issues from symptoms and state.
        
        Input:
            - query: User's problem description
            - current_state: Current system state
            - recent_changes: Recent changes from DB
        """
        query = input_data.get('query', '').lower()
        state = input_data.get('current_state', {})
        changes = input_data.get('recent_changes', [])
        
        issues = []
        reasoning_steps = []
        
        # Store original query for context
        original_query = input_data.get('query', '')
        
        # 1. Check for error keywords in query
        error_keywords = {
            'not working': 'service_issue',
            'won\'t start': 'start_failure',
            'can\'t start': 'start_failure',
            'cannot start': 'start_failure',
            'crashed': 'crash',
            'slow': 'performance',
            'timeout': 'timeout',
            'connection refused': 'port_issue',
            'permission denied': 'permission',
            'not responding': 'hung',
            'failed': 'failure',
            'error': 'error',
            'down': 'service_down',
            'stopped': 'service_stopped',
            'restart': 'restart_needed',
            'install': 'installation',
            'uninstall': 'uninstallation',
            'update': 'update',
            'changed': 'config_change',
            'modified': 'config_change',
            'what': 'query',
            'when': 'query',
            'why': 'query',
            'how': 'query',
        }
        
        detected_types = []
        for keyword, issue_type in error_keywords.items():
            if keyword in query:
                detected_types.append(issue_type)
                reasoning_steps.append(f"Detected '{keyword}' → {issue_type}")
        
        # 2. Extract mentioned components
        mentioned_components = self._extract_components(query)
        if mentioned_components:
            reasoning_steps.append(f"Components mentioned: {mentioned_components}")
        
        # 3. Check for installation/command queries
        installation_keywords = ['install', 'installed', 'npm', 'node', 'python', 'pip', 'package', 'command not found', 'not recognized']
        is_installation_query = any(keyword in query for keyword in installation_keywords)
        
        if is_installation_query:
            reasoning_steps.append("Installation/command query detected")
            issues.append({
                'type': 'installation_issue',
                'query': original_query,
                'severity': 'medium'
            })
        
        # 4. If it's a general monitoring query (what/when/show/list recent), analyze recent changes
        is_general_query = any(q in query for q in ['what happened', 'when did', 'show me', 'list recent', 'recent changes'])
        
        if is_general_query and not is_installation_query:
            reasoning_steps.append(f"General query detected, analyzing {len(changes)} recent changes")
            # Add recent changes as context
            for change in changes[:5]:
                issues.append({
                    'type': 'recent_change',
                    'component': change.get('component', 'system'),
                    'change_type': change.get('change_type'),
                    'timestamp': change.get('timestamp'),
                    'details': str(change.get('details', ''))[:200],
                    'severity': change.get('severity', 'info'),
                    'query_context': original_query
                })
        
        # 5. Check recent changes for errors (only if not an installation query)
        error_changes = [c for c in changes if c.get('severity') in ('error', 'critical')]
        if error_changes and not is_installation_query:
            for change in error_changes[:3]:
                issues.append({
                    'type': 'recent_error',
                    'component': change.get('component'),
                    'timestamp': change.get('timestamp'),
                    'details': str(change.get('details', ''))[:200],
                    'severity': 'high'
                })
            reasoning_steps.append(f"Found {len(error_changes)} recent errors")
        
        # 6. Check recent service stops/failures (only if relevant)
        failures = [c for c in changes if c.get('change_type') in ('stopped', 'failed', 'error')]
        if not is_installation_query and failures:
            for failure in failures[:3]:
                issues.append({
                    'type': 'service_failure',
                    'component': failure.get('component'),
                    'timestamp': failure.get('timestamp'),
                    'change_type': failure.get('change_type'),
                    'severity': 'high'
                })
        
        # 7. Check current state for issues
        services = state.get('services', {})
        
        # Handle both dict and list formats for services
        if isinstance(services, dict):
            for service_name, service_data in services.items():
                if isinstance(service_data, dict):
                    status = service_data.get('status', '')
                    if status in ('stopped', 'failed', 'dead'):
                        # Check if this service is relevant
                        if any(comp.lower() in service_name.lower() for comp in mentioned_components):
                            issues.append({
                                'type': 'service_down',
                                'component': service_name,
                                'status': status,
                                'severity': 'critical'
                            })
                            reasoning_steps.append(f"Service {service_name} is {status}")
        elif isinstance(services, list):
            # Services provided as a list of names - check for mentions
            for service_name in services:
                if isinstance(service_name, str):
                    if any(comp.lower() in service_name.lower() for comp in mentioned_components):
                        reasoning_steps.append(f"Service {service_name} is mentioned")
        
        # Calculate confidence
        confidence = min(0.95, 0.3 + (len(issues) * 0.1) + (len(detected_types) * 0.15))
        
        return AgentResult(
            agent_name=self.name,
            success=len(issues) > 0,
            data={
                'issues': issues,
                'detected_types': detected_types,
                'mentioned_components': mentioned_components,
                'error_changes_count': len(error_changes)
            },
            confidence=confidence,
            reasoning="\n".join(reasoning_steps) if reasoning_steps else "No specific patterns detected"
        )
    
    def _extract_components(self, query: str) -> List[str]:
        """Extract component names from query."""
        known_components = [
            'nginx', 'apache', 'httpd', 'mysql', 'postgresql', 'postgres',
            'redis', 'mongodb', 'docker', 'kubernetes', 'node', 'python',
            'java', 'api', 'webapp', 'website', 'server', 'database', 'db',
            'cache', 'queue', 'rabbitmq', 'kafka', 'elasticsearch', 'grafana',
            'prometheus', 'jenkins', 'gitlab', 'sshd', 'cron', 'systemd',
            'firewall', 'iptables', 'ufw', 'ssl', 'https', 'http'
        ]
        
        found = []
        query_lower = query.lower()
        for comp in known_components:
            if comp in query_lower:
                found.append(comp)
        
        return found


class RootCauseAgent(BaseAgent):
    """
    Finds why something is broken.
    
    Uses causal graph to trace back from symptoms to root cause.
    """
    
    def __init__(self, causal_graph: CausalGraphEngine):
        super().__init__("Root Cause Agent")
        self.causal_graph = causal_graph
    
    def process(self, input_data: Dict) -> AgentResult:
        """
        Find root cause using causal reasoning.
        
        Input:
            - issues: List of issues from DiagnosisAgent
            - recent_changes: Recent changes for learning
        """
        issues = input_data.get('issues', [])
        changes = input_data.get('recent_changes', [])
        
        if not issues:
            return AgentResult(
                agent_name=self.name,
                success=False,
                data={'root_causes': []},
                confidence=0.0,
                reasoning="No issues provided for analysis"
            )
        
        root_causes = []
        reasoning_steps = []
        
        for issue in issues:
            component = issue.get('component', '')
            if not component:
                continue
            
            reasoning_steps.append(f"Analyzing issue in {component}...")
            
            # Find root cause using causal graph
            analysis = self.causal_graph.find_root_cause(
                symptom=component,
                recent_changes=changes
            )
            
            if analysis.get('root_cause'):
                root_causes.append({
                    'symptom': component,
                    'root_cause': analysis['root_cause'],
                    'causal_chain': analysis.get('causal_chain', []),
                    'confidence': analysis.get('confidence', 0.5),
                    'edge_type': analysis.get('edge_type', ''),
                    'evidence': analysis.get('evidence'),
                    'explanation': analysis.get('explanation', '')
                })
                reasoning_steps.append(
                    f"  → Root cause: {analysis['root_cause']} "
                    f"(confidence: {analysis.get('confidence', 0):.0%})"
                )
        
        # Calculate overall confidence
        if root_causes:
            avg_confidence = sum(rc['confidence'] for rc in root_causes) / len(root_causes)
        else:
            avg_confidence = 0.0
        
        return AgentResult(
            agent_name=self.name,
            success=len(root_causes) > 0,
            data={'root_causes': root_causes},
            confidence=avg_confidence,
            reasoning="\n".join(reasoning_steps)
        )


class FixGenerationAgent(BaseAgent):
    """
    Suggests solutions for identified root causes.
    
    Generates safe, reversible fix scripts.
    """
    
    def __init__(self, platform: str = 'linux'):
        super().__init__("Fix Generation Agent")
        self.fix_generator = FixGenerator(platform)
    
    def process(self, input_data: Dict) -> AgentResult:
        """
        Generate fixes for root causes.
        
        Input:
            - root_causes: List of root cause analyses
        """
        root_causes = input_data.get('root_causes', [])
        
        if not root_causes:
            return AgentResult(
                agent_name=self.name,
                success=False,
                data={'fixes': []},
                confidence=0.0,
                reasoning="No root causes provided"
            )
        
        fixes = []
        reasoning_steps = []
        
        for rc in root_causes:
            reasoning_steps.append(f"Generating fix for: {rc.get('root_cause')}")
            
            fix = self.fix_generator.generate_fix(rc)
            
            if fix:
                fixes.append({
                    'root_cause': rc.get('root_cause'),
                    'symptom': rc.get('symptom'),
                    'fix': fix,
                    'formatted': self.fix_generator.format_for_display(fix)
                })
                reasoning_steps.append(
                    f"  → Generated {fix.complexity} complexity fix "
                    f"(safe: {fix.safe}, reversible: {fix.reversible})"
                )
        
        # Calculate confidence based on fix quality
        if fixes:
            safe_count = sum(1 for f in fixes if f['fix'].safe)
            reversible_count = sum(1 for f in fixes if f['fix'].reversible)
            confidence = 0.5 + (safe_count / len(fixes) * 0.25) + (reversible_count / len(fixes) * 0.25)
        else:
            confidence = 0.0
        
        return AgentResult(
            agent_name=self.name,
            success=len(fixes) > 0,
            data={'fixes': fixes},
            confidence=confidence,
            reasoning="\n".join(reasoning_steps)
        )


class ValidationAgent(BaseAgent):
    """
    Validates fixes for safety and correctness.
    
    Cross-checks fixes against system state and best practices.
    """
    
    def __init__(self):
        super().__init__("Validation Agent")
    
    def process(self, input_data: Dict) -> AgentResult:
        """
        Validate proposed fixes.
        
        Input:
            - fixes: List of generated fixes
            - current_state: Current system state
        """
        fixes = input_data.get('fixes', [])
        state = input_data.get('current_state', {})
        
        validated = []
        reasoning_steps = []
        
        for fix_data in fixes:
            fix = fix_data.get('fix')
            if not fix:
                continue
            
            validation = {
                'safe': fix.safe,
                'warnings': list(fix.warnings),
                'issues': []
            }
            
            # Check if target service exists
            target = fix_data.get('root_cause', '')
            services = state.get('services', {})
            
            if target and target not in str(services):
                validation['warnings'].append(
                    f"Service '{target}' not found in current state"
                )
            
            # Check for potential side effects
            if 'stop' in fix.script.lower():
                validation['warnings'].append(
                    "Stopping service may affect dependent services"
                )
            
            # Score the fix
            score = 10
            if not fix.safe:
                score -= 5
                validation['issues'].append("Fix marked as unsafe")
            if not fix.reversible:
                score -= 2
            score -= len(validation['warnings']) * 0.5
            
            validation['score'] = max(0, score)
            validation['approved'] = validation['score'] >= 5 and fix.safe
            
            validated.append({
                **fix_data,
                'validation': validation
            })
            
            reasoning_steps.append(
                f"Validated fix for {target}: "
                f"score={validation['score']:.1f}, "
                f"approved={'✓' if validation['approved'] else '✗'}"
            )
        
        # Sort by score
        validated.sort(key=lambda x: x['validation']['score'], reverse=True)
        
        approved_count = sum(1 for v in validated if v['validation']['approved'])
        confidence = approved_count / len(validated) if validated else 0.0
        
        return AgentResult(
            agent_name=self.name,
            success=approved_count > 0,
            data={'validated_fixes': validated},
            confidence=confidence,
            reasoning="\n".join(reasoning_steps)
        )


class OrchestratorAgent:
    """
    Coordinates all agents to solve problems.
    
    Pipeline:
    User Query → Diagnosis → Root Cause → Fix Gen → Validation → Best Fix
    """
    
    def __init__(self, database=None, platform: str = 'linux'):
        self.database = database
        self.causal_graph = CausalGraphEngine(database)
        
        self.agents = {
            'diagnosis': DiagnosisAgent(),
            'root_cause': RootCauseAgent(self.causal_graph),
            'fix_generation': FixGenerationAgent(platform),
            'validation': ValidationAgent()
        }
        
        logger.info("OrchestratorAgent initialized with 4 specialized agents")
    
    def solve(self, query: str, 
              current_state: Dict = None,
              recent_changes: List[Dict] = None) -> Dict:
        """
        Orchestrate agents to solve a problem.
        
        Args:
            query: User's problem description
            current_state: Current system state
            recent_changes: Recent changes from database
        
        Returns:
            Complete analysis with diagnosis, root cause, and recommended fix
        """
        results = {}
        
        # Step 1: Diagnosis
        diagnosis_result = self.agents['diagnosis'].process({
            'query': query,
            'current_state': current_state or {},
            'recent_changes': recent_changes or []
        })
        results['diagnosis'] = diagnosis_result
        
        if not diagnosis_result.success:
            return self._format_response(results, None, query, recent_changes)
        
        # Step 2: Root Cause Analysis
        root_cause_result = self.agents['root_cause'].process({
            'issues': diagnosis_result.data.get('issues', []),
            'recent_changes': recent_changes or []
        })
        results['root_cause'] = root_cause_result
        
        if not root_cause_result.success:
            return self._format_response(results, None, query, recent_changes)
        
        # Step 3: Fix Generation
        fix_result = self.agents['fix_generation'].process({
            'root_causes': root_cause_result.data.get('root_causes', [])
        })
        results['fix_generation'] = fix_result
        
        if not fix_result.success:
            return self._format_response(results, None, query, recent_changes)
        
        # Step 4: Validation
        validation_result = self.agents['validation'].process({
            'fixes': fix_result.data.get('fixes', []),
            'current_state': current_state or {}
        })
        results['validation'] = validation_result
        
        # Select best fix
        validated_fixes = validation_result.data.get('validated_fixes', [])
        best_fix = validated_fixes[0] if validated_fixes else None
        
        return self._format_response(results, best_fix, query, recent_changes)
    
    def _format_response(self, results: Dict, best_fix: Optional[Dict], 
                        query: str = '', recent_changes: List = None) -> Dict:
        """Format the orchestrator response."""
        response = {
            'success': best_fix is not None,
            'stages': {},
            'query': query
        }
        
        # Include each stage's results
        for stage_name, result in results.items():
            if isinstance(result, AgentResult):
                response['stages'][stage_name] = {
                    'agent': result.agent_name,
                    'success': result.success,
                    'confidence': result.confidence,
                    'reasoning': result.reasoning,
                    'data': result.data
                }
        
        # Best fix
        if best_fix:
            response['recommended_fix'] = {
                'root_cause': best_fix.get('root_cause'),
                'symptom': best_fix.get('symptom'),
                'explanation': best_fix['fix'].explanation if best_fix.get('fix') else '',
                'script': best_fix['fix'].script if best_fix.get('fix') else '',
                'undo_script': best_fix['fix'].undo_script if best_fix.get('fix') else '',
                'safe': best_fix['fix'].safe if best_fix.get('fix') else False,
                'reversible': best_fix['fix'].reversible if best_fix.get('fix') else False,
                'formatted': best_fix.get('formatted', ''),
                'validation': best_fix.get('validation', {})
            }
            
            # Calculate overall confidence
            confidences = [r.confidence for r in results.values() if isinstance(r, AgentResult)]
            response['overall_confidence'] = sum(confidences) / len(confidences) if confidences else 0.0
        else:
            response['recommended_fix'] = None
            
            # Generate a dynamic fallback based on what we found
            fallback = self._generate_dynamic_fallback(results, query, recent_changes or [])
            response['fallback_message'] = fallback['message']
            response['fallback_analysis'] = fallback.get('analysis', {})
            response['overall_confidence'] = fallback.get('confidence', 0.3)
            # Even without a fix, mark as success if we have analysis
            response['success'] = fallback.get('has_analysis', False)
        
        return response
    
    def _generate_dynamic_fallback(self, results: Dict, query: str, 
                                   recent_changes: List) -> Dict:
        """Generate a dynamic fallback response based on query and data."""
        query_lower = query.lower()
        
        # Get diagnosis data
        diagnosis = results.get('diagnosis')
        diagnosis_data = diagnosis.data if diagnosis else {}
        issues = diagnosis_data.get('issues', [])
        detected_types = diagnosis_data.get('detected_types', [])
        components = diagnosis_data.get('mentioned_components', [])
        
        # Check for informational queries
        info_keywords = ['what', 'when', 'show', 'list', 'recent', 'history', 'last']
        is_info_query = any(kw in query_lower for kw in info_keywords)
        
        if is_info_query and issues:
            # Build informational response
            analysis = []
            for issue in issues[:5]:
                if issue.get('type') == 'recent_change':
                    comp = issue.get('component', 'Unknown')
                    change_type = issue.get('change_type', 'change')
                    timestamp = issue.get('timestamp', '')
                    details = issue.get('details', '')[:100]
                    analysis.append({
                        'component': comp,
                        'type': change_type,
                        'timestamp': timestamp,
                        'summary': details
                    })
            
            if analysis:
                return {
                    'message': f"Found {len(analysis)} recent system changes related to your query.",
                    'analysis': {'recent_activity': analysis},
                    'confidence': 0.7,
                    'has_analysis': True
                }
        
        # Check for specific component queries
        if components:
            comp_changes = [
                c for c in recent_changes 
                if any(comp.lower() in str(c).lower() for comp in components)
            ]
            if comp_changes:
                analysis = []
                for c in comp_changes[:5]:
                    analysis.append({
                        'component': c.get('component'),
                        'type': c.get('change_type'),
                        'timestamp': c.get('timestamp'),
                        'severity': c.get('severity', 'info')
                    })
                return {
                    'message': f"Found {len(comp_changes)} changes related to {', '.join(components)}.",
                    'analysis': {'component_changes': analysis},
                    'confidence': 0.6,
                    'has_analysis': True
                }
        
        # Check for issue type queries
        if detected_types:
            return {
                'message': f"Detected issue types: {', '.join(detected_types)}. "
                          f"Analyzed {len(recent_changes)} recent changes but couldn't find a specific root cause.",
                'analysis': {
                    'detected_types': detected_types,
                    'changes_analyzed': len(recent_changes)
                },
                'confidence': 0.4,
                'has_analysis': True
            }
        
        # Generic fallback
        return {
            'message': "I analyzed your query but couldn't find specific system changes to match. "
                      "Try asking about specific services, recent errors, or what changed recently.",
            'analysis': {'hint': 'Try: "What changed today?" or "Show recent errors"'},
            'confidence': 0.2,
            'has_analysis': False
        }
    
    def get_agent_summary(self) -> Dict:
        """Get summary of all agents."""
        return {
            name: {
                'type': agent.__class__.__name__,
                'description': agent.__doc__.strip().split('\n')[0] if agent.__doc__ else ''
            }
            for name, agent in self.agents.items()
        }
    
    def get_causal_graph_stats(self) -> Dict:
        """Get causal graph statistics."""
        return self.causal_graph.get_graph_stats()
