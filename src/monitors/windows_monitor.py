"""
Windows-specific system monitor for SystemStateRAG.
Monitors Windows Event Logs, Registry, and Services.
"""

import logging
import time
from pathlib import Path
from typing import Dict, List, Optional, Set
from datetime import datetime, timedelta

from .base_monitor import (
    BaseMonitor,
    ChangeEvent,
    ChangeCategory,
    ChangeType,
    Severity,
)
from .file_monitor import FileMonitor

logger = logging.getLogger(__name__)

# Windows-specific imports (only available on Windows)
try:
    import win32evtlog
    import win32con
    import win32api
    import win32service
    import win32serviceutil
    import winreg
    WINDOWS_AVAILABLE = True
except ImportError:
    WINDOWS_AVAILABLE = False
    logger.warning("Windows modules not available. WindowsMonitor will be limited.")


class WindowsEventLogMonitor(BaseMonitor):
    """Monitor Windows Event Logs for system changes."""
    
    # Event log sources to monitor
    LOG_SOURCES = ['System', 'Application']
    
    # Event IDs to watch for
    IMPORTANT_EVENT_IDS = {
        # Service events
        7000: ('Service failed to start', Severity.ERROR),
        7001: ('Service dependency failed', Severity.ERROR),
        7009: ('Service timeout', Severity.WARNING),
        7034: ('Service crashed', Severity.ERROR),
        7035: ('Service control', Severity.INFO),
        7036: ('Service state changed', Severity.INFO),
        7040: ('Service start type changed', Severity.WARNING),
        7045: ('New service installed', Severity.WARNING),
        
        # Application events
        1000: ('Application error', Severity.ERROR),
        1001: ('Application hang', Severity.WARNING),
        1002: ('Application crash', Severity.ERROR),
        
        # Windows Installer
        11707: ('Installation succeeded', Severity.INFO),
        11708: ('Installation failed', Severity.ERROR),
        11724: ('Removal completed', Severity.INFO),
        
        # Security
        4624: ('Successful login', Severity.INFO),
        4625: ('Failed login', Severity.WARNING),
    }
    
    def __init__(self, poll_interval: int = 30):
        """
        Initialize the Windows Event Log monitor.
        
        Args:
            poll_interval: Seconds between event log checks
        """
        super().__init__("WindowsEventLog")
        self.poll_interval = poll_interval
        self._last_record_numbers: Dict[str, int] = {}
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop for event logs."""
        if not WINDOWS_AVAILABLE:
            logger.warning("Windows modules not available")
            return
        
        # Initialize last record numbers
        for source in self.LOG_SOURCES:
            try:
                handle = win32evtlog.OpenEventLog(None, source)
                flags = win32evtlog.EVENTLOG_BACKWARDS_READ | win32evtlog.EVENTLOG_SEQUENTIAL_READ
                events = win32evtlog.ReadEventLog(handle, flags, 0)
                if events:
                    self._last_record_numbers[source] = events[0].RecordNumber
                win32evtlog.CloseEventLog(handle)
            except Exception as e:
                logger.error(f"Failed to initialize event log {source}: {e}")
        
        while self._running:
            for source in self.LOG_SOURCES:
                try:
                    self._check_event_log(source)
                except Exception as e:
                    logger.error(f"Error checking event log {source}: {e}")
            
            time.sleep(self.poll_interval)
    
    def _check_event_log(self, source: str) -> None:
        """Check an event log for new events."""
        handle = win32evtlog.OpenEventLog(None, source)
        flags = win32evtlog.EVENTLOG_BACKWARDS_READ | win32evtlog.EVENTLOG_SEQUENTIAL_READ
        
        try:
            last_record = self._last_record_numbers.get(source, 0)
            new_events = []
            
            while True:
                events = win32evtlog.ReadEventLog(handle, flags, 0)
                if not events:
                    break
                
                for event in events:
                    if event.RecordNumber <= last_record:
                        # Already processed
                        break
                    
                    if event.EventID in self.IMPORTANT_EVENT_IDS:
                        new_events.append(event)
                else:
                    continue
                break
            
            # Update last record number
            if new_events:
                self._last_record_numbers[source] = new_events[0].RecordNumber
            
            # Process new events (oldest first)
            for event in reversed(new_events):
                self._process_event(event, source)
                
        finally:
            win32evtlog.CloseEventLog(handle)
    
    def _process_event(self, event, source: str) -> None:
        """Process a Windows event and emit a change."""
        event_id = event.EventID & 0xFFFF  # Mask to get actual event ID
        description, severity = self.IMPORTANT_EVENT_IDS.get(
            event_id, ('Unknown event', Severity.INFO)
        )
        
        # Determine category and change type
        if event_id in range(7000, 7100):
            category = ChangeCategory.SERVICE
            if event_id in (7000, 7001, 7034):
                change_type = ChangeType.ERROR
            elif event_id == 7045:
                change_type = ChangeType.INSTALLED
            else:
                change_type = ChangeType.MODIFIED
        elif event_id in (11707, 11724, 11708):
            category = ChangeCategory.PACKAGE
            if event_id == 11707:
                change_type = ChangeType.INSTALLED
            elif event_id == 11724:
                change_type = ChangeType.UNINSTALLED
            else:
                change_type = ChangeType.ERROR
        else:
            category = ChangeCategory.ERROR
            change_type = ChangeType.ERROR
        
        # Extract source name from event
        component = event.SourceName or 'unknown'
        
        change = ChangeEvent.create(
            category=category,
            component=component,
            change_type=change_type,
            details={
                'event_id': event_id,
                'event_log': source,
                'description': description,
                'message': self._get_event_message(event),
                'computer': event.ComputerName,
            },
            severity=severity,
            platform='Windows',
            timestamp=event.TimeGenerated,
        )
        
        self._add_change(change)
    
    def _get_event_message(self, event) -> str:
        """Extract message from event data."""
        try:
            if event.StringInserts:
                return ' | '.join(str(s) for s in event.StringInserts if s)
        except Exception:
            pass
        return ''


class WindowsServiceMonitor(BaseMonitor):
    """Monitor Windows services for state changes."""
    
    # Services to monitor
    IMPORTANT_SERVICES = [
        'nginx', 'Apache2.4', 'W3SVC', 'MSSQLSERVER', 'MySQL',
        'PostgreSQL', 'MongoDB', 'Redis', 'RabbitMQ',
        'Spooler', 'BITS', 'wuauserv',
    ]
    
    def __init__(self, poll_interval: int = 30):
        """
        Initialize the service monitor.
        
        Args:
            poll_interval: Seconds between service checks
        """
        super().__init__("WindowsService")
        self.poll_interval = poll_interval
        self._service_states: Dict[str, int] = {}
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop for services."""
        if not WINDOWS_AVAILABLE:
            logger.warning("Windows modules not available")
            return
        
        # Get initial service states
        self._update_service_states()
        
        while self._running:
            time.sleep(self.poll_interval)
            
            try:
                self._check_services()
            except Exception as e:
                logger.error(f"Error checking services: {e}")
    
    def _update_service_states(self) -> Dict[str, int]:
        """Get current state of all services."""
        states = {}
        try:
            for service in self._get_all_services():
                try:
                    status = win32serviceutil.QueryServiceStatus(service)
                    states[service] = status[1]  # Current state
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"Error getting service states: {e}")
        return states
    
    def _get_all_services(self) -> List[str]:
        """Get list of all services."""
        try:
            hscm = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_ENUMERATE_SERVICE)
            services = win32service.EnumServicesStatus(hscm, win32service.SERVICE_WIN32, win32service.SERVICE_STATE_ALL)
            win32service.CloseServiceHandle(hscm)
            return [s[0] for s in services]
        except Exception as e:
            logger.error(f"Error enumerating services: {e}")
            return self.IMPORTANT_SERVICES
    
    def _check_services(self) -> None:
        """Check for service state changes."""
        new_states = self._update_service_states()
        
        for service, new_state in new_states.items():
            old_state = self._service_states.get(service)
            
            if old_state is not None and old_state != new_state:
                self._emit_service_change(service, old_state, new_state)
        
        self._service_states = new_states
    
    def _emit_service_change(self, service: str, old_state: int, new_state: int) -> None:
        """Emit a change event for service state change."""
        state_names = {
            win32service.SERVICE_STOPPED: 'stopped',
            win32service.SERVICE_START_PENDING: 'starting',
            win32service.SERVICE_STOP_PENDING: 'stopping',
            win32service.SERVICE_RUNNING: 'running',
            win32service.SERVICE_CONTINUE_PENDING: 'continuing',
            win32service.SERVICE_PAUSE_PENDING: 'pausing',
            win32service.SERVICE_PAUSED: 'paused',
        }
        
        old_name = state_names.get(old_state, f'unknown({old_state})')
        new_name = state_names.get(new_state, f'unknown({new_state})')
        
        # Determine change type and severity
        if new_state == win32service.SERVICE_RUNNING:
            change_type = ChangeType.STARTED
            severity = Severity.INFO
        elif new_state == win32service.SERVICE_STOPPED:
            change_type = ChangeType.STOPPED
            severity = Severity.WARNING
        else:
            change_type = ChangeType.MODIFIED
            severity = Severity.INFO
        
        change = ChangeEvent.create(
            category=ChangeCategory.SERVICE,
            component=service,
            change_type=change_type,
            details={
                'old_state': old_name,
                'new_state': new_name,
                'message': f"Service '{service}' changed from {old_name} to {new_name}",
            },
            severity=severity,
            platform='Windows',
        )
        
        self._add_change(change)


class WindowsMonitor(BaseMonitor):
    """
    Composite monitor for Windows systems.
    
    Combines file monitoring, event log monitoring, and service monitoring.
    """
    
    # Default paths to monitor on Windows
    DEFAULT_PATHS = [
        Path("C:/nginx/conf"),
        Path("C:/Apache24/conf"),
        Path("C:/Windows/System32/drivers/etc"),
        Path("C:/ProgramData/MySQL/MySQL Server 8.0"),
    ]
    
    def __init__(
        self,
        config_paths: Optional[List[Path]] = None,
        poll_interval: int = 30,
        debounce_seconds: float = 2.0
    ):
        """
        Initialize the Windows monitor.
        
        Args:
            config_paths: Paths to monitor for file changes
            poll_interval: Seconds between event/service checks
            debounce_seconds: Debounce time for file changes
        """
        super().__init__("Windows")
        
        self.config_paths = config_paths or self.DEFAULT_PATHS
        self.poll_interval = poll_interval
        self.debounce_seconds = debounce_seconds
        
        # Child monitors
        self._file_monitor: Optional[FileMonitor] = None
        self._event_monitor: Optional[WindowsEventLogMonitor] = None
        self._service_monitor: Optional[WindowsServiceMonitor] = None
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop - start child monitors."""
        # File monitor
        valid_paths = [p for p in self.config_paths if p.exists()]
        if valid_paths:
            self._file_monitor = FileMonitor(
                valid_paths,
                debounce_seconds=self.debounce_seconds,
                platform='Windows'
            )
            self._file_monitor.add_callback(self._add_change)
            self._file_monitor.start()
        
        # Windows-specific monitors
        if WINDOWS_AVAILABLE:
            self._event_monitor = WindowsEventLogMonitor(self.poll_interval)
            self._event_monitor.add_callback(self._add_change)
            self._event_monitor.start()
            
            self._service_monitor = WindowsServiceMonitor(self.poll_interval)
            self._service_monitor.add_callback(self._add_change)
            self._service_monitor.start()
        else:
            logger.warning("Windows-specific monitoring disabled (modules not available)")
        
        # Keep running until stopped
        while self._running:
            time.sleep(1)
    
    def stop(self) -> None:
        """Stop all child monitors."""
        self._running = False
        
        if self._file_monitor:
            self._file_monitor.stop()
        if self._event_monitor:
            self._event_monitor.stop()
        if self._service_monitor:
            self._service_monitor.stop()
        
        super().stop()
    
    @staticmethod
    def get_current_system_state() -> Dict:
        """
        Get current Windows system state.
        
        Returns:
            Dictionary with service states, open ports, etc.
        """
        state = {
            'platform': 'Windows',
            'timestamp': datetime.now().isoformat(),
            'services': {},
            'ports': [],
        }
        
        if not WINDOWS_AVAILABLE:
            return state
        
        # Get service states
        try:
            import subprocess
            result = subprocess.run(
                ['sc', 'query', 'type=', 'service', 'state=', 'all'],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            current_service = None
            for line in result.stdout.split('\n'):
                line = line.strip()
                if line.startswith('SERVICE_NAME:'):
                    current_service = line.split(':', 1)[1].strip()
                elif line.startswith('STATE') and current_service:
                    state_parts = line.split()
                    if len(state_parts) >= 4:
                        state['services'][current_service] = state_parts[3]
        except Exception as e:
            logger.error(f"Error getting service states: {e}")
        
        # Get open ports
        try:
            result = subprocess.run(
                ['netstat', '-ano'],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            for line in result.stdout.split('\n'):
                if 'LISTENING' in line:
                    parts = line.split()
                    if len(parts) >= 2:
                        addr = parts[1]
                        if ':' in addr:
                            port = addr.split(':')[-1]
                            if port.isdigit():
                                state['ports'].append({
                                    'port': int(port),
                                    'address': addr,
                                    'pid': parts[-1] if parts[-1].isdigit() else None
                                })
        except Exception as e:
            logger.error(f"Error getting open ports: {e}")
        
        return state


if __name__ == "__main__":
    # Test Windows monitor
    logging.basicConfig(level=logging.DEBUG)
    
    if not WINDOWS_AVAILABLE:
        print("Windows modules not available. Cannot test.")
    else:
        monitor = WindowsMonitor()
        
        def on_change(change: ChangeEvent):
            print(f"Change: {change.to_dict()}")
        
        monitor.add_callback(on_change)
        monitor.start()
        
        print("Monitoring for 60 seconds...")
        time.sleep(60)
        
        monitor.stop()
        print("Test complete")
