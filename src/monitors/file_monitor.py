"""
File system monitor for SystemStateRAG.
Uses watchdog to monitor configuration files for changes.
"""

import hashlib
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional, Set
from datetime import datetime
import threading

from watchdog.observers import Observer
from watchdog.events import (
    FileSystemEventHandler,
    FileCreatedEvent,
    FileModifiedEvent,
    FileDeletedEvent,
    FileMovedEvent,
)

from .base_monitor import (
    BaseMonitor,
    ChangeEvent,
    ChangeCategory,
    ChangeType,
    Severity,
)


logger = logging.getLogger(__name__)


class FileChangeHandler(FileSystemEventHandler):
    """Handles file system events from watchdog."""
    
    # File extensions to monitor
    MONITORED_EXTENSIONS = {
        '.conf', '.cfg', '.ini', '.json', '.yaml', '.yml',
        '.xml', '.properties', '.env', '.htaccess', '.pem',
        '.crt', '.key', '', # empty string for files without extension (like 'hosts')
    }
    
    # Files to always monitor regardless of extension
    IMPORTANT_FILES = {
        'hosts', 'nginx.conf', 'httpd.conf', 'apache2.conf',
        'my.cnf', 'postgresql.conf', 'pg_hba.conf',
        'sshd_config', 'ssh_config', '.env',
    }
    
    def __init__(
        self,
        callback,
        debounce_seconds: float = 2.0,
        platform: str = "Unknown"
    ):
        """
        Initialize the file change handler.
        
        Args:
            callback: Function to call with ChangeEvent for each change
            debounce_seconds: Time to wait after last event before reporting
            platform: Platform name for change events
        """
        super().__init__()
        self.callback = callback
        self.debounce_seconds = debounce_seconds
        self.platform = platform
        
        # Debouncing state
        self._pending_events: Dict[str, dict] = {}
        self._pending_lock = threading.Lock()
        self._file_hashes: Dict[str, str] = {}
        
        # Start debounce processor
        self._debounce_thread = threading.Thread(
            target=self._process_pending_events,
            daemon=True
        )
        self._debounce_running = True
        self._debounce_thread.start()
    
    def _should_monitor(self, path: Path) -> bool:
        """Check if a file should be monitored."""
        # Check extension
        if path.suffix.lower() in self.MONITORED_EXTENSIONS:
            return True
        
        # Check if it's an important file
        if path.name.lower() in self.IMPORTANT_FILES:
            return True
        
        return False
    
    def _compute_hash(self, file_path: Path) -> Optional[str]:
        """Compute SHA256 hash of a file."""
        try:
            if not file_path.exists() or not file_path.is_file():
                return None
            
            sha256 = hashlib.sha256()
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    sha256.update(chunk)
            return sha256.hexdigest()
        except (IOError, PermissionError) as e:
            logger.debug(f"Could not hash file {file_path}: {e}")
            return None
    
    def _has_content_changed(self, file_path: Path) -> bool:
        """Check if file content has actually changed using hash."""
        path_str = str(file_path)
        new_hash = self._compute_hash(file_path)
        
        if new_hash is None:
            return True  # Assume changed if we can't read
        
        old_hash = self._file_hashes.get(path_str)
        self._file_hashes[path_str] = new_hash
        
        if old_hash is None:
            return True  # First time seeing this file
        
        return new_hash != old_hash
    
    def _queue_event(
        self,
        path: str,
        change_type: ChangeType,
        details: dict
    ) -> None:
        """Queue an event for debouncing."""
        with self._pending_lock:
            self._pending_events[path] = {
                'path': path,
                'change_type': change_type,
                'details': details,
                'timestamp': time.time(),
            }
    
    def _process_pending_events(self) -> None:
        """Process pending events after debounce period."""
        while self._debounce_running:
            time.sleep(0.5)  # Check every 500ms
            
            current_time = time.time()
            events_to_emit = []
            
            with self._pending_lock:
                paths_to_remove = []
                for path, event_data in self._pending_events.items():
                    if current_time - event_data['timestamp'] >= self.debounce_seconds:
                        events_to_emit.append(event_data)
                        paths_to_remove.append(path)
                
                for path in paths_to_remove:
                    del self._pending_events[path]
            
            # Emit events outside the lock
            for event_data in events_to_emit:
                self._emit_change(
                    event_data['path'],
                    event_data['change_type'],
                    event_data['details']
                )
    
    def _emit_change(
        self,
        path: str,
        change_type: ChangeType,
        details: dict
    ) -> None:
        """Emit a change event via the callback."""
        file_path = Path(path)
        component = self._get_component_name(file_path)
        
        change = ChangeEvent.create(
            category=ChangeCategory.FILE,
            component=component,
            change_type=change_type,
            details={
                'file_path': str(file_path),
                'file_name': file_path.name,
                'parent_dir': str(file_path.parent),
                **details
            },
            severity=self._get_severity(file_path, change_type),
            platform=self.platform,
        )
        
        self.callback(change)
    
    def _get_component_name(self, file_path: Path) -> str:
        """Extract component name from file path."""
        path_str = str(file_path).lower()
        
        if 'nginx' in path_str:
            return 'nginx'
        elif 'apache' in path_str or 'httpd' in path_str:
            return 'apache'
        elif 'mysql' in path_str or 'my.cnf' in file_path.name.lower():
            return 'mysql'
        elif 'postgres' in path_str:
            return 'postgresql'
        elif 'hosts' in file_path.name.lower():
            return 'hosts'
        elif 'ssh' in path_str:
            return 'ssh'
        elif '.env' in file_path.name:
            return 'environment'
        elif 'ssl' in path_str or file_path.suffix in ('.pem', '.crt', '.key'):
            return 'ssl'
        else:
            return file_path.stem or 'config'
    
    def _get_severity(self, file_path: Path, change_type: ChangeType) -> Severity:
        """Determine severity based on file and change type."""
        path_str = str(file_path).lower()
        
        # Critical files
        if any(x in path_str for x in ['ssl', '.key', '.pem', 'passwd', 'shadow']):
            return Severity.WARNING
        
        # Service configuration
        if any(x in path_str for x in ['nginx', 'apache', 'mysql', 'postgres']):
            if change_type == ChangeType.DELETED:
                return Severity.ERROR
            return Severity.WARNING
        
        return Severity.INFO
    
    def on_created(self, event: FileCreatedEvent) -> None:
        """Handle file creation events."""
        if event.is_directory:
            return
        
        file_path = Path(event.src_path)
        if not self._should_monitor(file_path):
            return
        
        logger.debug(f"File created: {file_path}")
        self._queue_event(
            str(file_path),
            ChangeType.CREATED,
            {'event': 'created'}
        )
    
    def on_modified(self, event: FileModifiedEvent) -> None:
        """Handle file modification events."""
        if event.is_directory:
            return
        
        file_path = Path(event.src_path)
        if not self._should_monitor(file_path):
            return
        
        # Check if content actually changed
        if not self._has_content_changed(file_path):
            logger.debug(f"File touched but content unchanged: {file_path}")
            return
        
        logger.debug(f"File modified: {file_path}")
        self._queue_event(
            str(file_path),
            ChangeType.MODIFIED,
            {'event': 'modified'}
        )
    
    def on_deleted(self, event: FileDeletedEvent) -> None:
        """Handle file deletion events."""
        if event.is_directory:
            return
        
        file_path = Path(event.src_path)
        if not self._should_monitor(file_path):
            return
        
        logger.debug(f"File deleted: {file_path}")
        
        # Remove from hash cache
        path_str = str(file_path)
        if path_str in self._file_hashes:
            del self._file_hashes[path_str]
        
        self._queue_event(
            str(file_path),
            ChangeType.DELETED,
            {'event': 'deleted'}
        )
    
    def on_moved(self, event: FileMovedEvent) -> None:
        """Handle file move events."""
        if event.is_directory:
            return
        
        src_path = Path(event.src_path)
        dest_path = Path(event.dest_path)
        
        # Only monitor if either path is relevant
        if not (self._should_monitor(src_path) or self._should_monitor(dest_path)):
            return
        
        logger.debug(f"File moved: {src_path} -> {dest_path}")
        self._queue_event(
            str(dest_path),
            ChangeType.MODIFIED,
            {
                'event': 'moved',
                'old_path': str(src_path),
                'new_path': str(dest_path)
            }
        )
    
    def stop(self) -> None:
        """Stop the debounce processor."""
        self._debounce_running = False


class FileMonitor(BaseMonitor):
    """
    Monitor file system for configuration changes.
    
    Uses the watchdog library to detect file changes in specified directories.
    """
    
    def __init__(
        self,
        paths: List[Path],
        debounce_seconds: float = 2.0,
        platform: str = "Unknown"
    ):
        """
        Initialize the file monitor.
        
        Args:
            paths: List of directories to monitor
            debounce_seconds: Time to wait after last event before reporting
            platform: Platform name for change events
        """
        super().__init__("FileMonitor")
        self.paths = [Path(p) for p in paths if Path(p).exists()]
        self.debounce_seconds = debounce_seconds
        self.platform = platform
        
        self._observer: Optional[Observer] = None
        self._handler: Optional[FileChangeHandler] = None
        
        logger.info(f"FileMonitor initialized with {len(self.paths)} paths")
        for path in self.paths:
            logger.debug(f"  Monitoring: {path}")
    
    def _monitor_loop(self) -> None:
        """Main monitoring loop using watchdog."""
        if not self.paths:
            logger.warning("No valid paths to monitor")
            return
        
        self._handler = FileChangeHandler(
            callback=self._add_change,
            debounce_seconds=self.debounce_seconds,
            platform=self.platform
        )
        
        self._observer = Observer()
        
        for path in self.paths:
            try:
                self._observer.schedule(
                    self._handler,
                    str(path),
                    recursive=True
                )
                logger.debug(f"Scheduled monitoring for: {path}")
            except Exception as e:
                logger.error(f"Failed to monitor {path}: {e}")
        
        self._observer.start()
        logger.info("File monitoring started")
        
        try:
            while self._running:
                time.sleep(1)
        finally:
            self._observer.stop()
            self._observer.join()
            if self._handler:
                self._handler.stop()
    
    def stop(self) -> None:
        """Stop the file monitor."""
        self._running = False
        if self._observer:
            self._observer.stop()
        if self._handler:
            self._handler.stop()
        super().stop()
    
    def get_monitored_paths(self) -> List[str]:
        """Get list of paths being monitored."""
        return [str(p) for p in self.paths]


if __name__ == "__main__":
    # Test file monitor
    import tempfile
    
    logging.basicConfig(level=logging.DEBUG)
    
    # Create a temporary directory for testing
    with tempfile.TemporaryDirectory() as tmpdir:
        test_path = Path(tmpdir)
        
        def on_change(change: ChangeEvent):
            print(f"Change detected: {change.to_dict()}")
        
        monitor = FileMonitor([test_path], debounce_seconds=1)
        monitor.add_callback(on_change)
        monitor.start()
        
        # Create and modify a test file
        test_file = test_path / "test.conf"
        print(f"Creating {test_file}")
        test_file.write_text("# Test config\nkey=value1")
        time.sleep(2)
        
        print(f"Modifying {test_file}")
        test_file.write_text("# Test config\nkey=value2")
        time.sleep(2)
        
        print(f"Deleting {test_file}")
        test_file.unlink()
        time.sleep(2)
        
        monitor.stop()
        print("Test complete")
