"""
Base monitor class for SystemStateRAG.
Defines the abstract interface and common data structures for all monitors.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any, Callable
import json
import threading


logger = logging.getLogger(__name__)


class ChangeCategory(str, Enum):
    """Categories of system changes."""
    FILE = "file"
    SERVICE = "service"
    PACKAGE = "package"
    REGISTRY = "registry"
    CONFIG = "config"
    NETWORK = "network"
    ERROR = "error"


class ChangeType(str, Enum):
    """Types of changes detected."""
    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"
    STARTED = "started"
    STOPPED = "stopped"
    INSTALLED = "installed"
    UNINSTALLED = "uninstalled"
    UPDATED = "updated"
    ERROR = "error"
    WARNING = "warning"


class Severity(str, Enum):
    """Severity levels for changes."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class ChangeEvent:
    """
    Represents a system change event.
    
    This is the standard schema for all changes detected by monitors.
    """
    timestamp: str
    platform: str
    category: str
    component: str
    change_type: str
    details: Dict[str, Any]
    severity: str = "info"
    id: Optional[int] = None
    indexed: bool = False
    
    @classmethod
    def create(
        cls,
        category: ChangeCategory | str,
        component: str,
        change_type: ChangeType | str,
        details: Dict[str, Any],
        severity: Severity | str = Severity.INFO,
        platform: Optional[str] = None,
        timestamp: Optional[datetime] = None,
    ) -> 'ChangeEvent':
        """
        Factory method to create a ChangeEvent with proper defaults.
        
        Args:
            category: Category of the change
            component: Component affected (e.g., 'nginx', 'apache')
            change_type: Type of change
            details: Additional details about the change
            severity: Severity level
            platform: Platform name (auto-detected if None)
            timestamp: Event timestamp (current time if None)
            
        Returns:
            New ChangeEvent instance
        """
        import platform as plat
        
        return cls(
            timestamp=(timestamp or datetime.now()).isoformat(),
            platform=platform or plat.system(),
            category=category.value if isinstance(category, ChangeCategory) else category,
            component=component,
            change_type=change_type.value if isinstance(change_type, ChangeType) else change_type,
            details=details,
            severity=severity.value if isinstance(severity, Severity) else severity,
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)
    
    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict())
    
    def to_embedding_text(self) -> str:
        """
        Convert to text format suitable for embedding.
        
        Returns:
            Human-readable text describing the change
        """
        details_str = ", ".join(f"{k}={v}" for k, v in self.details.items() if v)
        return (
            f"On {self.timestamp}, {self.change_type} {self.component} "
            f"({self.category}). {details_str}"
        )
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ChangeEvent':
        """Create ChangeEvent from dictionary."""
        return cls(**data)


class BaseMonitor(ABC):
    """
    Abstract base class for system monitors.
    
    All platform-specific monitors should inherit from this class
    and implement the required methods.
    """
    
    def __init__(self, name: str):
        """
        Initialize the monitor.
        
        Args:
            name: Name of the monitor for logging
        """
        self.name = name
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._changes: List[ChangeEvent] = []
        self._changes_lock = threading.Lock()
        self._callbacks: List[Callable[[ChangeEvent], None]] = []
        
        logger.info(f"Initialized monitor: {name}")
    
    @abstractmethod
    def _monitor_loop(self) -> None:
        """
        Main monitoring loop. Must be implemented by subclasses.
        
        This method should run continuously while self._running is True,
        detect changes, and call self._add_change() for each change found.
        """
        pass
    
    def start(self) -> None:
        """Start the monitor in a background thread."""
        if self._running:
            logger.warning(f"Monitor {self.name} is already running")
            return
        
        self._running = True
        self._thread = threading.Thread(
            target=self._safe_monitor_loop,
            name=f"Monitor-{self.name}",
            daemon=True
        )
        self._thread.start()
        logger.info(f"Started monitor: {self.name}")
    
    def _safe_monitor_loop(self) -> None:
        """Wrapper around _monitor_loop with error handling."""
        try:
            self._monitor_loop()
        except Exception as e:
            logger.error(f"Monitor {self.name} crashed: {e}", exc_info=True)
            self._running = False
    
    def stop(self) -> None:
        """Stop the monitor."""
        if not self._running:
            return
        
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        logger.info(f"Stopped monitor: {self.name}")
    
    def is_running(self) -> bool:
        """Check if the monitor is running."""
        return self._running
    
    def _add_change(self, change: ChangeEvent) -> None:
        """
        Add a change to the queue and notify callbacks.
        
        Args:
            change: The change event to add
        """
        with self._changes_lock:
            self._changes.append(change)
        
        logger.debug(f"Change detected: {change.component} - {change.change_type}")
        
        # Notify callbacks
        for callback in self._callbacks:
            try:
                callback(change)
            except Exception as e:
                logger.error(f"Callback error: {e}")
    
    def get_changes(self, clear: bool = True) -> List[ChangeEvent]:
        """
        Get all detected changes.
        
        Args:
            clear: If True, clear the changes after returning
            
        Returns:
            List of ChangeEvent objects
        """
        with self._changes_lock:
            changes = list(self._changes)
            if clear:
                self._changes.clear()
        return changes
    
    def add_callback(self, callback: Callable[[ChangeEvent], None]) -> None:
        """
        Add a callback to be notified of changes.
        
        Args:
            callback: Function to call with each new ChangeEvent
        """
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[ChangeEvent], None]) -> None:
        """Remove a callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
        return False


class CompositeMonitor(BaseMonitor):
    """
    A monitor that combines multiple monitors into one.
    
    Useful for aggregating changes from different sources.
    """
    
    def __init__(self, monitors: List[BaseMonitor]):
        """
        Initialize the composite monitor.
        
        Args:
            monitors: List of monitors to combine
        """
        super().__init__("Composite")
        self._monitors = monitors
        
        # Forward changes from child monitors
        for monitor in monitors:
            monitor.add_callback(self._on_child_change)
    
    def _on_child_change(self, change: ChangeEvent) -> None:
        """Handle change from child monitor."""
        self._add_change(change)
    
    def _monitor_loop(self) -> None:
        """Composite monitor doesn't have its own loop."""
        pass
    
    def start(self) -> None:
        """Start all child monitors."""
        self._running = True
        for monitor in self._monitors:
            monitor.start()
        logger.info(f"Started composite monitor with {len(self._monitors)} children")
    
    def stop(self) -> None:
        """Stop all child monitors."""
        self._running = False
        for monitor in self._monitors:
            monitor.stop()
        logger.info("Stopped composite monitor")
