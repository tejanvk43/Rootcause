"""
Auto-Remediation Engine with safety controls.
Executes approved fixes automatically with rollback capability.
"""

import logging
import subprocess
import json
from typing import Dict, List, Optional, Callable
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import uuid
import threading
import time

logger = logging.getLogger(__name__)


class RemediationStatus(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTING = "executing"
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


class RiskLevel(Enum):
    LOW = "low"          # Auto-execute
    MEDIUM = "medium"    # Requires confirmation
    HIGH = "high"        # Requires admin approval
    CRITICAL = "critical"  # Manual only


@dataclass
class RemediationAction:
    """A remediation action to be executed."""
    id: str
    name: str
    description: str
    script: str
    undo_script: Optional[str]
    risk_level: RiskLevel
    status: RemediationStatus = RemediationStatus.PENDING
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    approved_at: Optional[str] = None
    approved_by: Optional[str] = None
    executed_at: Optional[str] = None
    completed_at: Optional[str] = None
    result: Optional[Dict] = None
    rollback_result: Optional[Dict] = None
    dry_run_output: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'script': self.script,
            'undo_script': self.undo_script,
            'risk_level': self.risk_level.value,
            'status': self.status.value,
            'created_at': self.created_at,
            'approved_at': self.approved_at,
            'approved_by': self.approved_by,
            'executed_at': self.executed_at,
            'completed_at': self.completed_at,
            'result': self.result,
            'rollback_result': self.rollback_result,
            'dry_run_output': self.dry_run_output
        }


class AutoRemediationEngine:
    """
    Automatic remediation with safety controls.
    
    Features:
    - Risk-based approval workflow
    - Dry-run before execution
    - Automatic rollback on failure
    - Audit logging
    - Rate limiting
    """
    
    # Risk level thresholds for auto-execution
    AUTO_EXECUTE_LEVELS = {RiskLevel.LOW}
    
    # Maximum concurrent remediations
    MAX_CONCURRENT = 3
    
    # Cooldown between same-type remediations (seconds)
    REMEDIATION_COOLDOWN = 60
    
    def __init__(self, 
                 platform: str = 'windows',
                 storage_path: Path = None,
                 on_status_change: Callable = None):
        """
        Initialize the auto-remediation engine.
        
        Args:
            platform: 'windows' or 'linux'
            storage_path: Path for persistence
            on_status_change: Callback when status changes
        """
        self.platform = platform
        self.storage_path = storage_path or Path('data/remediations.json')
        self.on_status_change = on_status_change
        
        # Pending and completed actions
        self.actions: Dict[str, RemediationAction] = {}
        
        # Rate limiting: action_type -> last_execution_time
        self.last_execution: Dict[str, float] = {}
        
        # Currently executing count
        self.executing_count = 0
        self._lock = threading.Lock()
        
        # Load existing actions
        self._load()
        
        logger.info(f"AutoRemediationEngine initialized (platform: {platform})")
    
    def create_remediation(self,
                          name: str,
                          description: str,
                          script: str,
                          undo_script: Optional[str] = None,
                          risk_level: RiskLevel = None,
                          metadata: Dict = None) -> RemediationAction:
        """
        Create a new remediation action.
        
        Args:
            name: Short name for the action
            description: What this remediation does
            script: The script to execute
            undo_script: Script to undo the action
            risk_level: Override auto-detected risk level
            metadata: Additional metadata
        
        Returns:
            The created RemediationAction
        """
        action_id = str(uuid.uuid4())[:8]
        
        # Auto-detect risk level if not provided
        if risk_level is None:
            risk_level = self._assess_risk(script)
        
        action = RemediationAction(
            id=action_id,
            name=name,
            description=description,
            script=script,
            undo_script=undo_script,
            risk_level=risk_level
        )
        
        self.actions[action_id] = action
        self._save()
        
        logger.info(f"Created remediation {action_id}: {name} (risk: {risk_level.value})")
        
        # Auto-approve low-risk actions
        if risk_level in self.AUTO_EXECUTE_LEVELS:
            self.approve(action_id, approved_by='auto')
        
        return action
    
    def _assess_risk(self, script: str) -> RiskLevel:
        """Assess risk level of a script."""
        script_lower = script.lower()
        
        # Critical patterns
        critical_patterns = [
            'rm -rf /', 'del /f /s /q c:\\',
            'format', 'fdisk', 'mkfs',
            'drop database', 'drop table',
            'shutdown', 'reboot',
            'iptables -f', 'netsh advfirewall reset'
        ]
        
        # High risk patterns
        high_patterns = [
            'rm -rf', 'del /s /q',
            'systemctl stop', 'net stop',
            'kill -9', 'taskkill /f',
            'chmod 777', 'icacls * /grant',
            'passwd', 'net user',
            'apt remove', 'yum remove', 'choco uninstall'
        ]
        
        # Medium risk patterns
        medium_patterns = [
            'systemctl restart', 'net start',
            'service restart',
            'apt install', 'yum install', 'choco install',
            'chmod', 'chown', 'icacls',
            'mv ', 'move ', 'rename'
        ]
        
        for pattern in critical_patterns:
            if pattern in script_lower:
                return RiskLevel.CRITICAL
        
        for pattern in high_patterns:
            if pattern in script_lower:
                return RiskLevel.HIGH
        
        for pattern in medium_patterns:
            if pattern in script_lower:
                return RiskLevel.MEDIUM
        
        return RiskLevel.LOW
    
    def approve(self, action_id: str, approved_by: str = 'user') -> bool:
        """
        Approve a remediation action.
        
        Args:
            action_id: ID of the action to approve
            approved_by: Who approved it
        
        Returns:
            True if approved and execution started
        """
        if action_id not in self.actions:
            logger.error(f"Action {action_id} not found")
            return False
        
        action = self.actions[action_id]
        
        if action.status != RemediationStatus.PENDING:
            logger.warning(f"Action {action_id} is not pending (status: {action.status})")
            return False
        
        action.status = RemediationStatus.APPROVED
        action.approved_at = datetime.now().isoformat()
        action.approved_by = approved_by
        
        self._save()
        self._notify_status_change(action)
        
        logger.info(f"Approved remediation {action_id} by {approved_by}")
        
        # Start execution in background
        threading.Thread(target=self._execute, args=(action_id,), daemon=True).start()
        
        return True
    
    def reject(self, action_id: str, reason: str = None) -> bool:
        """Reject a remediation action."""
        if action_id not in self.actions:
            return False
        
        action = self.actions[action_id]
        action.status = RemediationStatus.REJECTED
        action.result = {'reason': reason or 'Rejected by user'}
        
        self._save()
        self._notify_status_change(action)
        
        logger.info(f"Rejected remediation {action_id}")
        return True
    
    def dry_run(self, action_id: str) -> Dict:
        """
        Perform a dry run of the remediation.
        
        Returns what would happen without actually executing.
        """
        if action_id not in self.actions:
            return {'error': 'Action not found'}
        
        action = self.actions[action_id]
        
        # Parse script to show what would happen
        analysis = {
            'action_id': action_id,
            'name': action.name,
            'risk_level': action.risk_level.value,
            'commands': [],
            'warnings': [],
            'estimated_impact': ''
        }
        
        # Analyze each line
        lines = action.script.strip().split('\n')
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#') or line.startswith('REM'):
                continue
            
            cmd_analysis = self._analyze_command(line)
            analysis['commands'].append(cmd_analysis)
            
            if cmd_analysis.get('warning'):
                analysis['warnings'].append(cmd_analysis['warning'])
        
        # Estimate impact
        if action.risk_level == RiskLevel.CRITICAL:
            analysis['estimated_impact'] = 'SEVERE - May cause system instability or data loss'
        elif action.risk_level == RiskLevel.HIGH:
            analysis['estimated_impact'] = 'HIGH - May affect running services'
        elif action.risk_level == RiskLevel.MEDIUM:
            analysis['estimated_impact'] = 'MODERATE - May require service restart'
        else:
            analysis['estimated_impact'] = 'LOW - Minimal impact expected'
        
        # Store dry run output
        action.dry_run_output = json.dumps(analysis, indent=2)
        self._save()
        
        return analysis
    
    def _analyze_command(self, command: str) -> Dict:
        """Analyze a single command."""
        cmd_lower = command.lower()
        
        result = {
            'command': command[:100],
            'type': 'unknown',
            'description': '',
            'warning': None
        }
        
        # Detect command type
        if 'restart' in cmd_lower or 'start' in cmd_lower:
            result['type'] = 'service_control'
            result['description'] = 'Controls a system service'
        elif 'stop' in cmd_lower or 'kill' in cmd_lower:
            result['type'] = 'process_termination'
            result['description'] = 'Stops a process or service'
            result['warning'] = 'May interrupt active connections'
        elif 'rm ' in cmd_lower or 'del ' in cmd_lower:
            result['type'] = 'file_deletion'
            result['description'] = 'Deletes files or directories'
            result['warning'] = 'Data may be permanently lost'
        elif 'chmod' in cmd_lower or 'icacls' in cmd_lower:
            result['type'] = 'permission_change'
            result['description'] = 'Modifies file/folder permissions'
        elif 'install' in cmd_lower:
            result['type'] = 'package_install'
            result['description'] = 'Installs software package'
        elif 'mv ' in cmd_lower or 'move ' in cmd_lower:
            result['type'] = 'file_move'
            result['description'] = 'Moves or renames files'
        else:
            result['description'] = 'Executes system command'
        
        return result
    
    def _execute(self, action_id: str):
        """Execute a remediation action."""
        if action_id not in self.actions:
            return
        
        action = self.actions[action_id]
        
        # Check rate limiting
        if not self._check_rate_limit(action.name):
            action.status = RemediationStatus.FAILED
            action.result = {'error': 'Rate limited - too many recent executions'}
            self._save()
            self._notify_status_change(action)
            return
        
        # Check concurrent limit
        with self._lock:
            if self.executing_count >= self.MAX_CONCURRENT:
                action.status = RemediationStatus.FAILED
                action.result = {'error': 'Too many concurrent remediations'}
                self._save()
                self._notify_status_change(action)
                return
            self.executing_count += 1
        
        try:
            action.status = RemediationStatus.EXECUTING
            action.executed_at = datetime.now().isoformat()
            self._save()
            self._notify_status_change(action)
            
            logger.info(f"Executing remediation {action_id}...")
            
            # Execute the script
            result = self._run_script(action.script)
            
            action.completed_at = datetime.now().isoformat()
            
            if result['success']:
                action.status = RemediationStatus.SUCCESS
                action.result = result
                logger.info(f"Remediation {action_id} succeeded")
            else:
                action.status = RemediationStatus.FAILED
                action.result = result
                logger.error(f"Remediation {action_id} failed: {result.get('error')}")
                
                # Attempt rollback if undo script exists
                if action.undo_script:
                    logger.info(f"Attempting rollback for {action_id}...")
                    rollback_result = self._run_script(action.undo_script)
                    action.rollback_result = rollback_result
                    
                    if rollback_result['success']:
                        action.status = RemediationStatus.ROLLED_BACK
                        logger.info(f"Rollback succeeded for {action_id}")
                    else:
                        logger.error(f"Rollback failed for {action_id}")
            
            # Update rate limit
            self.last_execution[action.name] = time.time()
            
        finally:
            with self._lock:
                self.executing_count -= 1
            
            self._save()
            self._notify_status_change(action)
    
    def _run_script(self, script: str) -> Dict:
        """Execute a script and return results."""
        try:
            if self.platform == 'windows':
                # Use PowerShell on Windows
                result = subprocess.run(
                    ['powershell', '-Command', script],
                    capture_output=True,
                    text=True,
                    timeout=120
                )
            else:
                # Use bash on Linux
                result = subprocess.run(
                    ['bash', '-c', script],
                    capture_output=True,
                    text=True,
                    timeout=120
                )
            
            return {
                'success': result.returncode == 0,
                'exit_code': result.returncode,
                'stdout': result.stdout[:2000] if result.stdout else '',
                'stderr': result.stderr[:2000] if result.stderr else '',
                'error': result.stderr[:500] if result.returncode != 0 else None
            }
            
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': 'Script execution timed out (120s)',
                'exit_code': -1
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'exit_code': -1
            }
    
    def _check_rate_limit(self, action_name: str) -> bool:
        """Check if action is rate limited."""
        last_time = self.last_execution.get(action_name, 0)
        return (time.time() - last_time) >= self.REMEDIATION_COOLDOWN
    
    def rollback(self, action_id: str) -> Dict:
        """Manually trigger rollback for an action."""
        if action_id not in self.actions:
            return {'error': 'Action not found'}
        
        action = self.actions[action_id]
        
        if not action.undo_script:
            return {'error': 'No undo script available'}
        
        if action.status not in (RemediationStatus.SUCCESS, RemediationStatus.FAILED):
            return {'error': f'Cannot rollback action in status: {action.status.value}'}
        
        logger.info(f"Manual rollback for {action_id}")
        
        result = self._run_script(action.undo_script)
        action.rollback_result = result
        
        if result['success']:
            action.status = RemediationStatus.ROLLED_BACK
        
        self._save()
        self._notify_status_change(action)
        
        return result
    
    def get_pending_actions(self) -> List[Dict]:
        """Get all pending actions requiring approval."""
        return [
            action.to_dict() 
            for action in self.actions.values()
            if action.status == RemediationStatus.PENDING
        ]
    
    def get_action_history(self, limit: int = 50) -> List[Dict]:
        """Get recent action history."""
        actions = sorted(
            self.actions.values(),
            key=lambda a: a.created_at,
            reverse=True
        )
        return [a.to_dict() for a in actions[:limit]]
    
    def get_action(self, action_id: str) -> Optional[Dict]:
        """Get a specific action."""
        if action_id in self.actions:
            return self.actions[action_id].to_dict()
        return None
    
    def get_stats(self) -> Dict:
        """Get remediation statistics."""
        status_counts = {}
        risk_counts = {}
        success_count = 0
        failed_count = 0
        pending_count = 0
        
        for action in self.actions.values():
            status_counts[action.status.value] = status_counts.get(action.status.value, 0) + 1
            risk_counts[action.risk_level.value] = risk_counts.get(action.risk_level.value, 0) + 1
            
            if action.status == RemediationStatus.SUCCESS:
                success_count += 1
            elif action.status == RemediationStatus.FAILED:
                failed_count += 1
            elif action.status == RemediationStatus.PENDING:
                pending_count += 1
        
        completed = success_count + failed_count
        success_rate = (success_count / completed * 100) if completed > 0 else 0.0
        
        return {
            'total_actions': len(self.actions),
            'pending': pending_count,
            'success': success_count,
            'failed': failed_count,
            'success_rate': success_rate,
            'by_status': status_counts,
            'by_risk': risk_counts,
            'currently_executing': self.executing_count
        }
    
    def _notify_status_change(self, action: RemediationAction):
        """Notify callback of status change."""
        if self.on_status_change:
            try:
                self.on_status_change(action.to_dict())
            except Exception as e:
                logger.error(f"Status change callback error: {e}")
    
    def _save(self):
        """Save actions to disk."""
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                'actions': {k: v.to_dict() for k, v in self.actions.items()},
                'saved_at': datetime.now().isoformat()
            }
            
            with open(self.storage_path, 'w') as f:
                json.dump(data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save remediations: {e}")
    
    def _load(self):
        """Load actions from disk."""
        try:
            if self.storage_path.exists():
                with open(self.storage_path, 'r') as f:
                    data = json.load(f)
                
                for action_id, action_data in data.get('actions', {}).items():
                    self.actions[action_id] = RemediationAction(
                        id=action_data['id'],
                        name=action_data['name'],
                        description=action_data['description'],
                        script=action_data['script'],
                        undo_script=action_data.get('undo_script'),
                        risk_level=RiskLevel(action_data['risk_level']),
                        status=RemediationStatus(action_data['status']),
                        created_at=action_data.get('created_at', ''),
                        approved_at=action_data.get('approved_at'),
                        approved_by=action_data.get('approved_by'),
                        executed_at=action_data.get('executed_at'),
                        completed_at=action_data.get('completed_at'),
                        result=action_data.get('result'),
                        rollback_result=action_data.get('rollback_result'),
                        dry_run_output=action_data.get('dry_run_output')
                    )
                
                logger.info(f"Loaded {len(self.actions)} remediation actions")
                
        except Exception as e:
            logger.error(f"Failed to load remediations: {e}")
