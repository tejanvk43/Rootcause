"""
Platform detection utility for SystemStateRAG.
Detects OS and returns platform-specific configuration.
"""

import platform
import logging
from pathlib import Path
from typing import Dict, List, Any
from dataclasses import dataclass, field


logger = logging.getLogger(__name__)


@dataclass
class PlatformInfo:
    """Container for platform-specific information."""
    os_name: str
    os_version: str
    is_windows: bool
    is_linux: bool
    config_paths: List[Path] = field(default_factory=list)
    log_paths: List[Path] = field(default_factory=list)
    service_manager: str = ""
    package_manager: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'os_name': self.os_name,
            'os_version': self.os_version,
            'is_windows': self.is_windows,
            'is_linux': self.is_linux,
            'config_paths': [str(p) for p in self.config_paths],
            'log_paths': [str(p) for p in self.log_paths],
            'service_manager': self.service_manager,
            'package_manager': self.package_manager,
        }


class PlatformDetector:
    """Detects the current platform and provides platform-specific paths."""
    
    # Windows paths to monitor
    WINDOWS_CONFIG_PATHS = [
        Path("C:/nginx/conf"),
        Path("C:/Apache24/conf"),
        Path("C:/Windows/System32/drivers/etc"),
        Path("C:/ProgramData/MySQL/MySQL Server 8.0"),
        Path("C:/inetpub/wwwroot"),
    ]
    
    WINDOWS_LOG_PATHS = [
        Path("C:/nginx/logs"),
        Path("C:/Apache24/logs"),
        Path("C:/Windows/System32/winevt/Logs"),
    ]
    
    # Linux paths to monitor
    LINUX_CONFIG_PATHS = [
        Path("/etc/nginx"),
        Path("/etc/apache2"),
        Path("/etc/httpd"),
        Path("/etc/mysql"),
        Path("/etc/postgresql"),
        Path("/etc/hosts"),
        Path("/etc/ssh"),
    ]
    
    LINUX_LOG_PATHS = [
        Path("/var/log/nginx"),
        Path("/var/log/apache2"),
        Path("/var/log/httpd"),
        Path("/var/log/mysql"),
        Path("/var/log/apt"),
        Path("/var/log/dnf"),
        Path("/var/log/syslog"),
    ]
    
    def __init__(self):
        """Initialize the platform detector."""
        self._platform_info: PlatformInfo | None = None
    
    def detect(self) -> PlatformInfo:
        """
        Detect the current platform and return configuration.
        
        Returns:
            PlatformInfo object with OS details and paths
        """
        if self._platform_info is not None:
            return self._platform_info
        
        system = platform.system().lower()
        version = platform.version()
        
        logger.info(f"Detected platform: {system} {version}")
        
        if system == 'windows':
            self._platform_info = self._get_windows_info(version)
        elif system == 'linux':
            self._platform_info = self._get_linux_info(version)
        else:
            # Fallback for other systems (macOS, etc.)
            logger.warning(f"Unsupported platform: {system}. Using Linux paths.")
            self._platform_info = self._get_linux_info(version)
            self._platform_info.os_name = system
        
        return self._platform_info
    
    def _get_windows_info(self, version: str) -> PlatformInfo:
        """Get Windows-specific platform information."""
        # Filter to only existing paths
        config_paths = [p for p in self.WINDOWS_CONFIG_PATHS if p.exists()]
        log_paths = [p for p in self.WINDOWS_LOG_PATHS if p.exists()]
        
        # Add common paths that should always be included
        hosts_path = Path("C:/Windows/System32/drivers/etc")
        if hosts_path.exists() and hosts_path not in config_paths:
            config_paths.append(hosts_path)
        
        logger.debug(f"Windows config paths found: {len(config_paths)}")
        logger.debug(f"Windows log paths found: {len(log_paths)}")
        
        return PlatformInfo(
            os_name='Windows',
            os_version=version,
            is_windows=True,
            is_linux=False,
            config_paths=config_paths,
            log_paths=log_paths,
            service_manager='sc',
            package_manager='winget',
        )
    
    def _get_linux_info(self, version: str) -> PlatformInfo:
        """Get Linux-specific platform information."""
        # Filter to only existing paths
        config_paths = [p for p in self.LINUX_CONFIG_PATHS if p.exists()]
        log_paths = [p for p in self.LINUX_LOG_PATHS if p.exists()]
        
        # Detect package manager
        package_manager = self._detect_linux_package_manager()
        
        logger.debug(f"Linux config paths found: {len(config_paths)}")
        logger.debug(f"Linux log paths found: {len(log_paths)}")
        logger.debug(f"Package manager: {package_manager}")
        
        return PlatformInfo(
            os_name='Linux',
            os_version=version,
            is_windows=False,
            is_linux=True,
            config_paths=config_paths,
            log_paths=log_paths,
            service_manager='systemctl',
            package_manager=package_manager,
        )
    
    def _detect_linux_package_manager(self) -> str:
        """Detect the Linux package manager."""
        if Path("/usr/bin/apt").exists():
            return "apt"
        elif Path("/usr/bin/dnf").exists():
            return "dnf"
        elif Path("/usr/bin/yum").exists():
            return "yum"
        elif Path("/usr/bin/pacman").exists():
            return "pacman"
        elif Path("/usr/bin/zypper").exists():
            return "zypper"
        return "unknown"
    
    def get_platform(self) -> Dict[str, Any]:
        """
        Get platform information as a dictionary.
        
        Returns:
            Dictionary with OS, config paths, log paths, etc.
        """
        info = self.detect()
        return info.to_dict()
    
    def get_monitor_paths(self) -> List[Path]:
        """
        Get all paths that should be monitored.
        
        Returns:
            List of Path objects to monitor
        """
        info = self.detect()
        return info.config_paths + info.log_paths
    
    def is_windows(self) -> bool:
        """Check if running on Windows."""
        return self.detect().is_windows
    
    def is_linux(self) -> bool:
        """Check if running on Linux."""
        return self.detect().is_linux


# Convenience function
def get_platform() -> Dict[str, Any]:
    """
    Get current platform information.
    
    Returns:
        Dictionary with OS details and platform-specific paths
    """
    detector = PlatformDetector()
    return detector.get_platform()


if __name__ == "__main__":
    # Test platform detection
    logging.basicConfig(level=logging.DEBUG)
    detector = PlatformDetector()
    info = detector.detect()
    print(f"Platform: {info.os_name} {info.os_version}")
    print(f"Config paths: {info.config_paths}")
    print(f"Log paths: {info.log_paths}")
