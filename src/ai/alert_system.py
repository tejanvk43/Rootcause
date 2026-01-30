"""
Real-time Alert System with severity-based routing.
Monitors system state and triggers alerts on anomalies.
"""

import logging
from typing import Dict, List, Optional, Callable, Set
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import threading
import time
import json
from pathlib import Path
from collections import deque

logger = logging.getLogger(__name__)


class AlertSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertStatus(Enum):
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    SUPPRESSED = "suppressed"


@dataclass
class Alert:
    """An alert triggered by the system."""
    id: str
    title: str
    message: str
    severity: AlertSeverity
    source: str  # Component that triggered the alert
    status: AlertStatus = AlertStatus.ACTIVE
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    acknowledged_at: Optional[str] = None
    acknowledged_by: Optional[str] = None
    resolved_at: Optional[str] = None
    auto_remediation_id: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    metadata: Dict = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'title': self.title,
            'message': self.message,
            'severity': self.severity.value,
            'source': self.source,
            'status': self.status.value,
            'created_at': self.created_at,
            'acknowledged_at': self.acknowledged_at,
            'acknowledged_by': self.acknowledged_by,
            'resolved_at': self.resolved_at,
            'auto_remediation_id': self.auto_remediation_id,
            'tags': self.tags,
            'metadata': self.metadata
        }


@dataclass
class AlertRule:
    """Rule for generating alerts."""
    id: str
    name: str
    condition: str  # e.g., "service_stopped", "error_rate > 10"
    severity: AlertSeverity
    message_template: str
    cooldown_seconds: int = 300  # Prevent alert spam
    auto_remediate: bool = False
    remediation_action: Optional[str] = None
    enabled: bool = True
    last_triggered: Optional[float] = None
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'condition': self.condition,
            'severity': self.severity.value,
            'message_template': self.message_template,
            'cooldown_seconds': self.cooldown_seconds,
            'auto_remediate': self.auto_remediate,
            'remediation_action': self.remediation_action,
            'enabled': self.enabled
        }


class AlertManager:
    """
    Manages alerts and alert rules.
    
    Features:
    - Rule-based alert generation
    - Severity-based routing
    - Alert deduplication
    - Auto-remediation integration
    - Notification callbacks
    """
    
    # Default alert rules
    DEFAULT_RULES = [
        AlertRule(
            id='svc_stopped',
            name='Service Stopped',
            condition='service_stopped',
            severity=AlertSeverity.ERROR,
            message_template='Service {component} has stopped unexpectedly',
            cooldown_seconds=300,
            auto_remediate=True,
            remediation_action='restart_service'
        ),
        AlertRule(
            id='high_cpu',
            name='High CPU Usage',
            condition='cpu_usage > 90',
            severity=AlertSeverity.WARNING,
            message_template='CPU usage at {value}% on {component}',
            cooldown_seconds=600
        ),
        AlertRule(
            id='high_memory',
            name='High Memory Usage',
            condition='memory_usage > 85',
            severity=AlertSeverity.WARNING,
            message_template='Memory usage at {value}% on {component}',
            cooldown_seconds=600
        ),
        AlertRule(
            id='disk_full',
            name='Disk Space Low',
            condition='disk_usage > 90',
            severity=AlertSeverity.CRITICAL,
            message_template='Disk usage at {value}% on {path}',
            cooldown_seconds=1800
        ),
        AlertRule(
            id='error_spike',
            name='Error Rate Spike',
            condition='error_rate > 10',
            severity=AlertSeverity.ERROR,
            message_template='Error rate spiked to {value} errors/min in {component}',
            cooldown_seconds=300
        ),
        AlertRule(
            id='config_change',
            name='Configuration Changed',
            condition='config_modified',
            severity=AlertSeverity.INFO,
            message_template='Configuration changed: {path}',
            cooldown_seconds=60
        ),
        AlertRule(
            id='port_conflict',
            name='Port Conflict',
            condition='port_conflict',
            severity=AlertSeverity.ERROR,
            message_template='Port {port} conflict detected between {services}',
            cooldown_seconds=120,
            auto_remediate=True,
            remediation_action='stop_conflicting_service'
        ),
    ]
    
    def __init__(self,
                 storage_path: Path = None,
                 on_alert: Callable = None,
                 remediation_engine = None):
        """
        Initialize the alert manager.
        
        Args:
            storage_path: Path for persistence
            on_alert: Callback when new alert is triggered
            remediation_engine: AutoRemediationEngine instance
        """
        self.storage_path = storage_path or Path('data/alerts.json')
        self.on_alert = on_alert
        self.remediation_engine = remediation_engine
        
        # Active and historical alerts
        self.alerts: Dict[str, Alert] = {}
        
        # Alert rules
        self.rules: Dict[str, AlertRule] = {r.id: r for r in self.DEFAULT_RULES}
        
        # Recent events for rate-based rules
        self.event_window: deque = deque(maxlen=1000)
        
        # Suppressed sources (temporarily muted)
        self.suppressed_sources: Dict[str, float] = {}
        
        # Alert counter for IDs
        self._alert_counter = 0
        self._lock = threading.Lock()
        
        # Load existing data
        self._load()
        
        logger.info(f"AlertManager initialized with {len(self.rules)} rules")
    
    def check_condition(self, event: Dict) -> List[Alert]:
        """
        Check if an event triggers any alert rules.
        
        Args:
            event: System event to check
        
        Returns:
            List of triggered alerts
        """
        triggered = []
        
        # Add to event window
        self.event_window.append({
            **event,
            'timestamp': time.time()
        })
        
        for rule in self.rules.values():
            if not rule.enabled:
                continue
            
            # Check cooldown
            if rule.last_triggered:
                if time.time() - rule.last_triggered < rule.cooldown_seconds:
                    continue
            
            # Check suppression
            source = event.get('component', event.get('source', 'unknown'))
            if source in self.suppressed_sources:
                if time.time() < self.suppressed_sources[source]:
                    continue
            
            # Evaluate rule condition
            if self._evaluate_condition(rule, event):
                alert = self._create_alert(rule, event)
                triggered.append(alert)
                rule.last_triggered = time.time()
        
        return triggered
    
    def _evaluate_condition(self, rule: AlertRule, event: Dict) -> bool:
        """Evaluate if a rule condition matches an event."""
        condition = rule.condition
        event_type = event.get('change_type', event.get('type', ''))
        
        # Simple condition matching
        if condition == 'service_stopped':
            return event_type in ('stopped', 'failed', 'crashed')
        
        if condition == 'config_modified':
            return event_type in ('modified', 'created', 'deleted') and \
                   'config' in str(event.get('path', '')).lower()
        
        if condition == 'port_conflict':
            return 'port' in str(event).lower() and \
                   ('conflict' in str(event).lower() or 'in use' in str(event).lower())
        
        # Threshold conditions
        if '>' in condition:
            parts = condition.split('>')
            metric = parts[0].strip()
            threshold = float(parts[1].strip())
            value = event.get(metric, event.get('value', 0))
            
            if isinstance(value, (int, float)):
                return value > threshold
        
        # Rate conditions (events per minute)
        if 'error_rate' in condition:
            threshold = float(condition.split('>')[1].strip())
            recent_errors = self._count_recent_errors(60)  # Last minute
            return recent_errors > threshold
        
        return False
    
    def _count_recent_errors(self, seconds: int) -> int:
        """Count error events in recent window."""
        cutoff = time.time() - seconds
        count = 0
        
        for event in self.event_window:
            if event.get('timestamp', 0) >= cutoff:
                if event.get('severity') in ('error', 'critical'):
                    count += 1
        
        return count
    
    def _create_alert(self, rule: AlertRule, event: Dict) -> Alert:
        """Create an alert from a rule and event."""
        with self._lock:
            self._alert_counter += 1
            alert_id = f"ALT-{self._alert_counter:05d}"
        
        # Format message - extract known keys to avoid conflict
        format_args = {
            'component': event.get('component', 'unknown'),
            'metric_value': event.get('value', 'N/A'),
            'path': event.get('path', ''),
            'port': event.get('port', ''),
            'services': event.get('services', ''),
            'service_name': event.get('service_name', ''),
            'error_count': event.get('error_count', 0),
            'event_type': event.get('event_type', ''),
        }
        
        try:
            message = rule.message_template.format(**format_args)
        except KeyError:
            # Fallback if template uses unexpected keys
            message = f"{rule.name}: {event.get('event_type', 'Event')} detected"
        
        alert = Alert(
            id=alert_id,
            title=rule.name,
            message=message,
            severity=rule.severity,
            source=event.get('component', event.get('source', 'system')),
            tags=event.get('tags', []),
            metadata={
                'rule_id': rule.id,
                'event': {k: str(v)[:100] for k, v in event.items()}
            }
        )
        
        self.alerts[alert_id] = alert
        self._save()
        
        logger.warning(f"Alert triggered: [{alert.severity.value}] {alert.title} - {alert.message}")
        
        # Notify callback
        if self.on_alert:
            try:
                self.on_alert(alert.to_dict())
            except Exception as e:
                logger.error(f"Alert callback error: {e}")
        
        # Trigger auto-remediation if configured
        if rule.auto_remediate and self.remediation_engine:
            self._trigger_remediation(alert, rule, event)
        
        return alert
    
    def _trigger_remediation(self, alert: Alert, rule: AlertRule, event: Dict):
        """Trigger auto-remediation for an alert."""
        try:
            from .fix_generator import FixGenerator
            
            component = event.get('component', 'unknown')
            platform = 'windows'  # TODO: detect
            
            generator = FixGenerator(platform)
            
            # Generate fix based on action type
            fix = generator.generate_fix({
                'root_cause': component,
                'issue_type': rule.remediation_action,
                'component': component
            })
            
            if fix:
                action = self.remediation_engine.create_remediation(
                    name=f"Auto-fix: {alert.title}",
                    description=f"Automatic remediation for alert: {alert.message}",
                    script=fix.script,
                    undo_script=fix.undo_script
                )
                
                alert.auto_remediation_id = action.id
                self._save()
                
                logger.info(f"Created auto-remediation {action.id} for alert {alert.id}")
            
        except Exception as e:
            logger.error(f"Failed to trigger remediation: {e}")
    
    def acknowledge(self, alert_id: str, user: str = 'user') -> bool:
        """Acknowledge an alert."""
        if alert_id not in self.alerts:
            return False
        
        alert = self.alerts[alert_id]
        alert.status = AlertStatus.ACKNOWLEDGED
        alert.acknowledged_at = datetime.now().isoformat()
        alert.acknowledged_by = user
        
        self._save()
        logger.info(f"Alert {alert_id} acknowledged by {user}")
        return True
    
    def resolve(self, alert_id: str) -> bool:
        """Resolve an alert."""
        if alert_id not in self.alerts:
            return False
        
        alert = self.alerts[alert_id]
        alert.status = AlertStatus.RESOLVED
        alert.resolved_at = datetime.now().isoformat()
        
        self._save()
        logger.info(f"Alert {alert_id} resolved")
        return True
    
    def suppress_source(self, source: str, duration_seconds: int = 3600) -> bool:
        """Temporarily suppress alerts from a source."""
        self.suppressed_sources[source] = time.time() + duration_seconds
        logger.info(f"Suppressed alerts from {source} for {duration_seconds}s")
        return True
    
    def get_active_alerts(self) -> List[Dict]:
        """Get all active (non-resolved) alerts."""
        return [
            alert.to_dict()
            for alert in self.alerts.values()
            if alert.status in (AlertStatus.ACTIVE, AlertStatus.ACKNOWLEDGED)
        ]
    
    def get_alerts_by_severity(self, severity: AlertSeverity) -> List[Dict]:
        """Get alerts by severity."""
        return [
            alert.to_dict()
            for alert in self.alerts.values()
            if alert.severity == severity and alert.status != AlertStatus.RESOLVED
        ]
    
    def get_alert_history(self, hours: int = 24, limit: int = 100) -> List[Dict]:
        """Get alert history."""
        cutoff = datetime.now() - timedelta(hours=hours)
        
        alerts = [
            alert for alert in self.alerts.values()
            if datetime.fromisoformat(alert.created_at) >= cutoff
        ]
        
        alerts.sort(key=lambda a: a.created_at, reverse=True)
        
        return [a.to_dict() for a in alerts[:limit]]
    
    def get_stats(self) -> Dict:
        """Get alert statistics."""
        active = sum(1 for a in self.alerts.values() if a.status == AlertStatus.ACTIVE)
        acknowledged = sum(1 for a in self.alerts.values() if a.status == AlertStatus.ACKNOWLEDGED)
        
        by_severity = {}
        for alert in self.alerts.values():
            if alert.status != AlertStatus.RESOLVED:
                sev = alert.severity.value
                by_severity[sev] = by_severity.get(sev, 0) + 1
        
        return {
            'total_alerts': len(self.alerts),
            'active': active,
            'acknowledged': acknowledged,
            'by_severity': by_severity,
            'suppressed_sources': len(self.suppressed_sources),
            'rules_enabled': sum(1 for r in self.rules.values() if r.enabled)
        }
    
    def add_rule(self, rule: AlertRule):
        """Add a custom alert rule."""
        self.rules[rule.id] = rule
        self._save()
    
    def disable_rule(self, rule_id: str) -> bool:
        """Disable an alert rule."""
        if rule_id in self.rules:
            self.rules[rule_id].enabled = False
            self._save()
            return True
        return False
    
    def _save(self):
        """Save alerts to disk."""
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                'alerts': {k: v.to_dict() for k, v in self.alerts.items()},
                'alert_counter': self._alert_counter,
                'custom_rules': [
                    r.to_dict() for r in self.rules.values() 
                    if r.id not in [dr.id for dr in self.DEFAULT_RULES]
                ],
                'saved_at': datetime.now().isoformat()
            }
            
            with open(self.storage_path, 'w') as f:
                json.dump(data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save alerts: {e}")
    
    def _load(self):
        """Load alerts from disk."""
        try:
            if self.storage_path.exists():
                with open(self.storage_path, 'r') as f:
                    data = json.load(f)
                
                self._alert_counter = data.get('alert_counter', 0)
                
                for alert_id, alert_data in data.get('alerts', {}).items():
                    self.alerts[alert_id] = Alert(
                        id=alert_data['id'],
                        title=alert_data['title'],
                        message=alert_data['message'],
                        severity=AlertSeverity(alert_data['severity']),
                        source=alert_data['source'],
                        status=AlertStatus(alert_data['status']),
                        created_at=alert_data.get('created_at', ''),
                        acknowledged_at=alert_data.get('acknowledged_at'),
                        acknowledged_by=alert_data.get('acknowledged_by'),
                        resolved_at=alert_data.get('resolved_at'),
                        auto_remediation_id=alert_data.get('auto_remediation_id'),
                        tags=alert_data.get('tags', []),
                        metadata=alert_data.get('metadata', {})
                    )
                
                logger.info(f"Loaded {len(self.alerts)} alerts")
                
        except Exception as e:
            logger.error(f"Failed to load alerts: {e}")
