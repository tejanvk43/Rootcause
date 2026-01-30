"""
Linux-specific system monitor for SystemStateRAG.
Monitors systemd journal, package logs, and configuration files.
"""

import logging
import time
import re
from pathlib import Path
from typing import Dict, List, Optional, Set
from datetime import datetime, timedelta
import subprocess

from .base_monitor import (
    BaseMonitor,
    ChangeEvent,
    ChangeCategory,
    ChangeType,
    Severity,
)
from .file_monitor import FileMonitor

logger = logging.getLogger(__name__)

# Linux-specific imports (only available on Linux)
try:
    from systemd import journal
    SYSTEMD_AVAILABLE = True
except ImportError:
    SYSTEMD_AVAILABLE = False
    logger.warning("systemd module not available. Journal monitoring will be limited.")


class SystemdJournalMonitor(BaseMonitor):
    """Monitor systemd journal for service and system events."""
    
    # Units to specifically watch
    IMPORTANT_UNITS = [
        'nginx', 'apache2', 'httpd', 'mysql', 'mariadb',
        'postgresql', 'mongodb', 'redis', 'rabbitmq',
        'docker', 'sshd', 'cron',
    ]
    
    # Priority levels (lower = more severe)
    PRIORITY_MAP = {
        0: Severity.CRITICAL,  # emerg
        1: Severity.CRITICAL,  # alert
        2: Severity.CRITICAL,  # crit
        3: Severity.ERROR,     # err
        4: Severity.WARNING,   # warning
        5: Severity.INFO,      # notice
        6: Severity.INFO,      # info
        7: Severity.INFO,      # debug
    }
    
    def __init__(self, poll_interval: int = 10):
        """
        Initialize the journal monitor.
        
        Args:
            poll_interval: Seconds between journal checks
        """
        super().__init__("SystemdJournal")
        self.poll_interval = poll_interval
        self._last_cursor: Optional[str] = None
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop for systemd journal."""
        if not SYSTEMD_AVAILABLE:
            logger.warning("systemd module not available, using fallback")
            self._monitor_loop_fallback()
            return
        
        j = journal.Reader()
        j.seek_tail()
        j.get_previous()  # Move to last entry
        
        while self._running:
            # Poll for new entries
            if j.wait(self.poll_interval * 1000) == journal.APPEND:
                for entry in j:
                    self._process_journal_entry(entry)
    
    def _monitor_loop_fallback(self) -> None:
        """Fallback monitoring using journalctl command."""
        # Get timestamp for starting point
        since = datetime.now()
        
        while self._running:
            time.sleep(self.poll_interval)
            
            try:
                # Use journalctl to get recent entries
                result = subprocess.run(
                    [
                        'journalctl',
                        '--since', since.strftime('%Y-%m-%d %H:%M:%S'),
                        '--output', 'json',
                        '--no-pager'
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                since = datetime.now()
                
                if result.returncode == 0:
                    import json
                    for line in result.stdout.strip().split('\n'):
                        if line:
                            try:
                                entry = json.loads(line)
                                self._process_journal_entry_dict(entry)
                            except json.JSONDecodeError:
                                pass
                                
            except FileNotFoundError:
                logger.warning("journalctl not found, disabling journal monitoring")
                break
            except Exception as e:
                logger.error(f"Error reading journal: {e}")
    
    def _process_journal_entry(self, entry) -> None:
        """Process a journal entry from systemd.journal."""
        unit = entry.get('_SYSTEMD_UNIT', '') or entry.get('UNIT', '')
        message = entry.get('MESSAGE', '')
        priority = entry.get('PRIORITY', 6)
        
        # Filter for important events
        if not self._is_important_entry(unit, message, priority):
            return
        
        severity = self.PRIORITY_MAP.get(priority, Severity.INFO)
        
        # Determine category and change type
        category, change_type = self._categorize_entry(unit, message)
        
        component = unit.replace('.service', '') if unit else 'system'
        
        change = ChangeEvent.create(
            category=category,
            component=component,
            change_type=change_type,
            details={
                'unit': unit,
                'message': str(message)[:500],  # Truncate long messages
                'priority': priority,
                'pid': entry.get('_PID'),
            },
            severity=severity,
            platform='Linux',
        )
        
        self._add_change(change)
    
    def _process_journal_entry_dict(self, entry: Dict) -> None:
        """Process a journal entry from JSON output."""
        unit = entry.get('_SYSTEMD_UNIT', '') or entry.get('UNIT', '')
        message = entry.get('MESSAGE', '')
        priority = int(entry.get('PRIORITY', 6))
        
        if not self._is_important_entry(unit, message, priority):
            return
        
        severity = self.PRIORITY_MAP.get(priority, Severity.INFO)
        category, change_type = self._categorize_entry(unit, message)
        component = unit.replace('.service', '') if unit else 'system'
        
        change = ChangeEvent.create(
            category=category,
            component=component,
            change_type=change_type,
            details={
                'unit': unit,
                'message': str(message)[:500],
                'priority': priority,
            },
            severity=severity,
            platform='Linux',
        )
        
        self._add_change(change)
    
    def _is_important_entry(self, unit: str, message: str, priority: int) -> bool:
        """Check if a journal entry is important enough to track."""
        # Always track errors and above
        if priority <= 4:
            return True
        
        # Track important units
        unit_base = unit.replace('.service', '').lower()
        if any(u in unit_base for u in self.IMPORTANT_UNITS):
            return True
        
        # Track specific messages
        important_patterns = [
            r'started|stopped|failed|error|fatal',
            r'listen|bind|port',
            r'permission denied|access denied',
            r'certificate|ssl|tls',
            r'connection refused|timeout',
        ]
        
        message_lower = message.lower() if isinstance(message, str) else ''
        return any(re.search(p, message_lower) for p in important_patterns)
    
    def _categorize_entry(self, unit: str, message: str) -> tuple:
        """Categorize a journal entry."""
        message_lower = message.lower() if isinstance(message, str) else ''
        
        # Service state changes
        if any(x in message_lower for x in ['started', 'starting']):
            return ChangeCategory.SERVICE, ChangeType.STARTED
        if any(x in message_lower for x in ['stopped', 'stopping', 'deactivat']):
            return ChangeCategory.SERVICE, ChangeType.STOPPED
        if any(x in message_lower for x in ['failed', 'error', 'fatal', 'crash']):
            return ChangeCategory.SERVICE, ChangeType.ERROR
        
        # Default
        return ChangeCategory.SERVICE, ChangeType.MODIFIED


class PackageLogMonitor(BaseMonitor):
    """Monitor package manager logs for software changes."""
    
    # Log files to monitor
    PACKAGE_LOGS = {
        'apt': [
            Path('/var/log/apt/history.log'),
            Path('/var/log/apt/term.log'),
        ],
        'dnf': [
            Path('/var/log/dnf.log'),
        ],
        'yum': [
            Path('/var/log/yum.log'),
        ],
    }
    
    def __init__(self, poll_interval: int = 60):
        """
        Initialize the package log monitor.
        
        Args:
            poll_interval: Seconds between log checks
        """
        super().__init__("PackageLog")
        self.poll_interval = poll_interval
        self._file_positions: Dict[str, int] = {}
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop for package logs."""
        # Find available log files
        log_files = []
        for manager, paths in self.PACKAGE_LOGS.items():
            for path in paths:
                if path.exists():
                    log_files.append((manager, path))
                    self._file_positions[str(path)] = path.stat().st_size
        
        if not log_files:
            logger.info("No package log files found")
            return
        
        logger.info(f"Monitoring {len(log_files)} package log files")
        
        while self._running:
            time.sleep(self.poll_interval)
            
            for manager, path in log_files:
                try:
                    self._check_log_file(manager, path)
                except Exception as e:
                    logger.error(f"Error checking {path}: {e}")
    
    def _check_log_file(self, manager: str, path: Path) -> None:
        """Check a log file for new entries."""
        path_str = str(path)
        current_size = path.stat().st_size
        last_position = self._file_positions.get(path_str, 0)
        
        if current_size <= last_position:
            return  # No new content
        
        with open(path, 'r', errors='ignore') as f:
            f.seek(last_position)
            new_content = f.read()
        
        self._file_positions[path_str] = current_size
        
        # Parse based on manager
        if manager == 'apt':
            self._parse_apt_log(new_content)
        elif manager in ('dnf', 'yum'):
            self._parse_rpm_log(new_content, manager)
    
    def _parse_apt_log(self, content: str) -> None:
        """Parse APT history log."""
        # APT history.log format:
        # Start-Date: 2024-01-15  10:30:00
        # Commandline: apt install nginx
        # Install: nginx:amd64 (1.24.0-1)
        # End-Date: 2024-01-15  10:30:05
        
        current_block = {}
        
        for line in content.split('\n'):
            line = line.strip()
            if not line:
                if current_block:
                    self._emit_apt_change(current_block)
                    current_block = {}
                continue
            
            if ':' in line:
                key, value = line.split(':', 1)
                current_block[key.strip()] = value.strip()
        
        if current_block:
            self._emit_apt_change(current_block)
    
    def _emit_apt_change(self, block: Dict) -> None:
        """Emit change event from APT log block."""
        for action in ['Install', 'Remove', 'Upgrade', 'Purge']:
            if action in block:
                packages = block[action]
                
                if action == 'Install':
                    change_type = ChangeType.INSTALLED
                elif action in ('Remove', 'Purge'):
                    change_type = ChangeType.UNINSTALLED
                else:
                    change_type = ChangeType.UPDATED
                
                change = ChangeEvent.create(
                    category=ChangeCategory.PACKAGE,
                    component='apt',
                    change_type=change_type,
                    details={
                        'packages': packages,
                        'action': action.lower(),
                        'commandline': block.get('Commandline', ''),
                    },
                    severity=Severity.INFO,
                    platform='Linux',
                )
                
                self._add_change(change)
    
    def _parse_rpm_log(self, content: str, manager: str) -> None:
        """Parse DNF/YUM log."""
        for line in content.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            # Look for install/remove/update patterns
            patterns = [
                (r'Installed:\s+(.+)', ChangeType.INSTALLED),
                (r'Erased:\s+(.+)', ChangeType.UNINSTALLED),
                (r'Upgraded:\s+(.+)', ChangeType.UPDATED),
            ]
            
            for pattern, change_type in patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    package = match.group(1)
                    
                    change = ChangeEvent.create(
                        category=ChangeCategory.PACKAGE,
                        component=manager,
                        change_type=change_type,
                        details={
                            'package': package,
                            'raw_line': line,
                        },
                        severity=Severity.INFO,
                        platform='Linux',
                    )
                    
                    self._add_change(change)
                    break


class LinuxMonitor(BaseMonitor):
    """
    Composite monitor for Linux systems.
    
    Combines file monitoring, journal monitoring, and package log monitoring.
    """
    
    # Default paths to monitor on Linux
    DEFAULT_PATHS = [
        Path("/etc/nginx"),
        Path("/etc/apache2"),
        Path("/etc/httpd"),
        Path("/etc/mysql"),
        Path("/etc/postgresql"),
        Path("/etc/hosts"),
        Path("/etc/ssh"),
    ]
    
    def __init__(
        self,
        config_paths: Optional[List[Path]] = None,
        poll_interval: int = 30,
        debounce_seconds: float = 2.0
    ):
        """
        Initialize the Linux monitor.
        
        Args:
            config_paths: Paths to monitor for file changes
            poll_interval: Seconds between service checks
            debounce_seconds: Debounce time for file changes
        """
        super().__init__("Linux")
        
        self.config_paths = config_paths or self.DEFAULT_PATHS
        self.poll_interval = poll_interval
        self.debounce_seconds = debounce_seconds
        
        # Child monitors
        self._file_monitor: Optional[FileMonitor] = None
        self._journal_monitor: Optional[SystemdJournalMonitor] = None
        self._package_monitor: Optional[PackageLogMonitor] = None
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop - start child monitors."""
        # File monitor
        valid_paths = [p for p in self.config_paths if p.exists()]
        if valid_paths:
            self._file_monitor = FileMonitor(
                valid_paths,
                debounce_seconds=self.debounce_seconds,
                platform='Linux'
            )
            self._file_monitor.add_callback(self._add_change)
            self._file_monitor.start()
        
        # Journal monitor
        self._journal_monitor = SystemdJournalMonitor(self.poll_interval)
        self._journal_monitor.add_callback(self._add_change)
        self._journal_monitor.start()
        
        # Package log monitor
        self._package_monitor = PackageLogMonitor(60)
        self._package_monitor.add_callback(self._add_change)
        self._package_monitor.start()
        
        # Keep running until stopped
        while self._running:
            time.sleep(1)
    
    def stop(self) -> None:
        """Stop all child monitors."""
        self._running = False
        
        if self._file_monitor:
            self._file_monitor.stop()
        if self._journal_monitor:
            self._journal_monitor.stop()
        if self._package_monitor:
            self._package_monitor.stop()
        
        super().stop()
    
    @staticmethod
    def get_current_system_state() -> Dict:
        """
        Get current Linux system state.
        
        Returns:
            Dictionary with service states, open ports, etc.
        """
        state = {
            'platform': 'Linux',
            'timestamp': datetime.now().isoformat(),
            'services': {},
            'ports': [],
        }
        
        # Get service states
        try:
            result = subprocess.run(
                ['systemctl', 'list-units', '--type=service', '--all', '--no-pager', '--plain'],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    parts = line.split()
                    if len(parts) >= 4 and parts[0].endswith('.service'):
                        service_name = parts[0].replace('.service', '')
                        service_state = parts[3] if len(parts) > 3 else 'unknown'
                        state['services'][service_name] = service_state
        except FileNotFoundError:
            logger.warning("systemctl not found")
        except Exception as e:
            logger.error(f"Error getting service states: {e}")
        
        # Get open ports
        try:
            result = subprocess.run(
                ['ss', '-tlnp'],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                for line in result.stdout.split('\n')[1:]:  # Skip header
                    parts = line.split()
                    if len(parts) >= 5:
                        local_addr = parts[3]
                        if ':' in local_addr:
                            port = local_addr.split(':')[-1]
                            if port.isdigit():
                                state['ports'].append({
                                    'port': int(port),
                                    'address': local_addr,
                                    'process': parts[-1] if len(parts) > 5 else None
                                })
        except FileNotFoundError:
            # Try netstat as fallback
            try:
                result = subprocess.run(
                    ['netstat', '-tlnp'],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                if result.returncode == 0:
                    for line in result.stdout.split('\n'):
                        if 'LISTEN' in line:
                            parts = line.split()
                            if len(parts) >= 4:
                                local_addr = parts[3]
                                if ':' in local_addr:
                                    port = local_addr.split(':')[-1]
                                    if port.isdigit():
                                        state['ports'].append({
                                            'port': int(port),
                                            'address': local_addr,
                                        })
            except Exception:
                pass
        except Exception as e:
            logger.error(f"Error getting open ports: {e}")
        
        return state


if __name__ == "__main__":
    # Test Linux monitor
    logging.basicConfig(level=logging.DEBUG)
    
    monitor = LinuxMonitor()
    
    def on_change(change: ChangeEvent):
        print(f"Change: {change.to_dict()}")
    
    monitor.add_callback(on_change)
    monitor.start()
    
    print("Monitoring for 60 seconds...")
    time.sleep(60)
    
    monitor.stop()
    print("Test complete")
