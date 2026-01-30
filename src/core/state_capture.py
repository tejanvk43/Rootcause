"""
Complete system state capture on startup.

This module provides comprehensive cross-platform system state capture including:
- System information (CPU, memory, disk, uptime)
- Services (systemd on Linux, Windows Services)
- Network state (listening ports, connections, interfaces)
- Configuration files (with content and hashes)
- Installed packages (dpkg/rpm on Linux, WMIC on Windows)
- Running processes
- Environment variables
- Recent logs (journalctl on Linux, Event Log on Windows)
"""

import os
import platform
import subprocess
import psutil
import hashlib
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class SystemStateCapture:
    """
    Capture complete system state on startup.
    
    Cross-platform: Works on Windows and Linux
    """
    
    def __init__(self, config: Dict = None):
        self.config = config or self._default_config()
        self.platform = platform.system().lower()
        logger.info(f"Initializing state capture for {self.platform}")
    
    def _default_config(self) -> Dict:
        """Default configuration for what to capture"""
        return {
            'monitor_paths': {
                'linux': [
                    '/etc/nginx',
                    '/etc/apache2',
                    '/etc/mysql',
                    '/etc/hosts',
                    '/etc/systemd/system',
                    '/etc/environment'
                ],
                'windows': [
                    'C:\\nginx\\conf',
                    'C:\\Apache24\\conf',
                    'C:\\ProgramData',
                    'C:\\Windows\\System32\\drivers\\etc'
                ]
            },
            'service_filters': [
                'nginx', 'apache', 'apache2', 'mysql', 'postgresql',
                'redis', 'mongodb', 'docker', 'containerd'
            ],
            'capture_logs': True,
            'log_lines': 100,
            'capture_processes': True,
            'capture_network': True
        }
    
    def capture_full_state(self) -> Dict:
        """
        Capture complete system state.
        
        Returns comprehensive snapshot of entire system.
        """
        logger.info("Starting full system state capture...")
        start_time = datetime.now()
        
        state = {
            'timestamp': start_time.isoformat(),
            'platform': self.platform,
            'system_info': self._capture_system_info(),
            'services': self._capture_services(),
            'network': self._capture_network(),
            'files': self._capture_files(),
            'packages': self._capture_packages(),
            'processes': self._capture_processes(),
            'environment': self._capture_environment(),
            'security': self._capture_security(),
            'logs': self._capture_logs() if self.config['capture_logs'] else {},
        }
        
        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(f"State capture completed in {elapsed:.2f}s")
        
        return state
    
    # ============================================================
    # SYSTEM INFO
    # ============================================================
    
    def _capture_system_info(self) -> Dict:
        """Capture OS and hardware information"""
        logger.debug("Capturing system info...")
        
        try:
            boot_time = datetime.fromtimestamp(psutil.boot_time())
            uptime_seconds = (datetime.now() - boot_time).total_seconds()
            
            return {
                'os': platform.system(),
                'os_version': platform.version(),
                'os_release': platform.release(),
                'hostname': platform.node(),
                'architecture': platform.machine(),
                'processor': platform.processor(),
                'python_version': platform.python_version(),
                'cpu_count': psutil.cpu_count(logical=False),
                'cpu_count_logical': psutil.cpu_count(logical=True),
                'memory_total_gb': round(psutil.virtual_memory().total / (1024**3), 2),
                'memory_available_gb': round(psutil.virtual_memory().available / (1024**3), 2),
                'memory_percent': psutil.virtual_memory().percent,
                'disk_total_gb': round(psutil.disk_usage('/').total / (1024**3), 2) if self.platform != 'windows' else round(psutil.disk_usage('C:\\').total / (1024**3), 2),
                'disk_free_gb': round(psutil.disk_usage('/').free / (1024**3), 2) if self.platform != 'windows' else round(psutil.disk_usage('C:\\').free / (1024**3), 2),
                'disk_percent': psutil.disk_usage('/').percent if self.platform != 'windows' else psutil.disk_usage('C:\\').percent,
                'boot_time': boot_time.isoformat(),
                'uptime_seconds': int(uptime_seconds),
                'uptime_human': self._format_uptime(uptime_seconds)
            }
        except Exception as e:
            logger.error(f"Error capturing system info: {e}")
            return {'error': str(e)}
    
    def _format_uptime(self, seconds: float) -> str:
        """Format uptime in human-readable form"""
        days = int(seconds // 86400)
        hours = int((seconds % 86400) // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{days}d {hours}h {minutes}m"
    
    # ============================================================
    # SERVICES
    # ============================================================
    
    def _capture_services(self) -> Dict:
        """Capture all services (systemd/Windows Services)"""
        logger.debug("Capturing services...")
        
        if self.platform == 'linux':
            return self._capture_services_linux()
        elif self.platform == 'windows':
            return self._capture_services_windows()
        else:
            return {}
    
    def _capture_services_linux(self) -> Dict:
        """Capture systemd services on Linux"""
        services = {}
        
        try:
            # Get list of all services
            result = subprocess.run(
                ['systemctl', 'list-units', '--type=service', '--all', '--no-pager'],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                lines = result.stdout.split('\n')[1:]  # Skip header
                
                for line in lines:
                    if not line.strip():
                        continue
                    
                    parts = line.split()
                    if len(parts) < 4:
                        continue
                    
                    service_name = parts[0].replace('.service', '')
                    
                    # Filter if configured
                    if self.config.get('service_filters'):
                        if not any(f in service_name.lower() 
                                 for f in self.config['service_filters']):
                            continue
                    
                    # Get detailed info for this service
                    detail = self._get_service_details_linux(service_name)
                    services[service_name] = detail
            
        except subprocess.TimeoutExpired:
            logger.error("Timeout capturing services")
        except Exception as e:
            logger.error(f"Error capturing services: {e}")
        
        return services
    
    def _get_service_details_linux(self, service_name: str) -> Dict:
        """Get detailed information about a specific service"""
        try:
            # Get status
            result = subprocess.run(
                ['systemctl', 'status', service_name, '--no-pager'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            output = result.stdout
            
            # Parse output
            status = 'unknown'
            pid = None
            start_time = None
            memory_mb = None
            
            for line in output.split('\n'):
                if 'Active:' in line:
                    if 'running' in line.lower():
                        status = 'running'
                    elif 'inactive' in line.lower():
                        status = 'inactive'
                    elif 'failed' in line.lower():
                        status = 'failed'
                    
                    # Extract start time
                    if 'since' in line:
                        try:
                            start_str = line.split('since')[1].split(';')[0].strip()
                            start_time = start_str
                        except:
                            pass
                
                elif 'Main PID:' in line:
                    try:
                        pid = int(line.split(':')[1].split()[0])
                    except:
                        pass
                
                elif 'Memory:' in line:
                    try:
                        mem_str = line.split(':')[1].strip()
                        if 'M' in mem_str:
                            memory_mb = float(mem_str.replace('M', ''))
                        elif 'K' in mem_str:
                            memory_mb = float(mem_str.replace('K', '')) / 1024
                    except:
                        pass
            
            # Check if enabled
            enabled_result = subprocess.run(
                ['systemctl', 'is-enabled', service_name],
                capture_output=True,
                text=True,
                timeout=5
            )
            enabled = enabled_result.stdout.strip() == 'enabled'
            
            return {
                'status': status,
                'enabled': enabled,
                'pid': pid,
                'start_time': start_time,
                'memory_mb': memory_mb,
                'captured_at': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Error getting details for {service_name}: {e}")
            return {'status': 'error', 'error': str(e)}
    
    def _capture_services_windows(self) -> Dict:
        """Capture Windows services"""
        services = {}
        
        try:
            # Use PowerShell to get services (more reliable than pywin32)
            result = subprocess.run(
                ['powershell', '-Command', 
                 'Get-Service | Select-Object Name, DisplayName, Status | ConvertTo-Json'],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                service_list = json.loads(result.stdout)
                
                # Handle single service or list
                if not isinstance(service_list, list):
                    service_list = [service_list]
                
                for service in service_list:
                    service_name = service.get('Name', '')
                    
                    # Filter if configured
                    if self.config.get('service_filters'):
                        if not any(f in service_name.lower() 
                                 for f in self.config['service_filters']):
                            continue
                    
                    services[service_name] = {
                        'display_name': service.get('DisplayName', ''),
                        'status': service.get('Status', 'Unknown').lower(),
                        'captured_at': datetime.now().isoformat()
                    }
        
        except Exception as e:
            logger.error(f"Error capturing Windows services: {e}")
            logger.info("Attempting fallback method...")
            
            # Fallback: Try using pywin32 if available
            try:
                import win32serviceutil
                import win32service
                
                resume = 0
                access = win32service.SC_MANAGER_ENUMERATE_SERVICE
                scm = win32service.OpenSCManager(None, None, access)
                
                try:
                    service_list = win32service.EnumServicesStatus(
                        scm, win32service.SERVICE_WIN32, win32service.SERVICE_STATE_ALL, resume
                    )
                    
                    for service in service_list:
                        service_name = service[0]
                        
                        if self.config.get('service_filters'):
                            if not any(f in service_name.lower() 
                                     for f in self.config['service_filters']):
                                continue
                        
                        try:
                            status = win32serviceutil.QueryServiceStatus(service_name)
                            
                            services[service_name] = {
                                'display_name': service[1],
                                'status': self._windows_service_state(status[1]),
                                'pid': status[5] if len(status) > 5 else None,
                                'captured_at': datetime.now().isoformat()
                            }
                        except Exception as e:
                            logger.debug(f"Could not query {service_name}: {e}")
                    
                finally:
                    win32service.CloseServiceHandle(scm)
                    
            except ImportError:
                logger.warning("pywin32 not available for fallback")
        
        return services
    
    def _windows_service_state(self, state_code: int) -> str:
        """Convert Windows service state code to string"""
        states = {
            1: 'stopped',
            2: 'start_pending',
            3: 'stop_pending',
            4: 'running',
            5: 'continue_pending',
            6: 'pause_pending',
            7: 'paused'
        }
        return states.get(state_code, 'unknown')
    
    # ============================================================
    # NETWORK
    # ============================================================
    
    def _capture_network(self) -> Dict:
        """Capture network state (ports, connections, interfaces)"""
        if not self.config.get('capture_network', True):
            return {}
        
        logger.debug("Capturing network state...")
        
        network = {
            'listening_ports': self._get_listening_ports(),
            'connections': self._get_connections(),
            'interfaces': self._get_network_interfaces()
        }
        
        return network
    
    def _get_listening_ports(self) -> Dict:
        """Get all listening ports and what's using them"""
        ports = {}
        
        try:
            connections = psutil.net_connections(kind='inet')
            
            for conn in connections:
                if conn.status == 'LISTEN':
                    port = conn.laddr.port
                    
                    # Get process info
                    process_name = 'unknown'
                    pid = conn.pid
                    
                    if pid:
                        try:
                            proc = psutil.Process(pid)
                            process_name = proc.name()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    
                    ports[str(port)] = {
                        'process': process_name,
                        'pid': pid,
                        'address': conn.laddr.ip,
                        'status': 'listening'
                    }
        
        except psutil.AccessDenied:
            logger.warning("Access denied for network connections (need admin)")
        except Exception as e:
            logger.error(f"Error capturing listening ports: {e}")
        
        return ports
    
    def _get_connections(self) -> List[Dict]:
        """Get active network connections"""
        connections = []
        
        try:
            conns = psutil.net_connections(kind='inet')
            
            # Limit to established connections (not all LISTEN)
            for conn in conns[:100]:  # Limit to first 100
                if conn.status == 'ESTABLISHED':
                    connections.append({
                        'local_addr': f"{conn.laddr.ip}:{conn.laddr.port}",
                        'remote_addr': f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else None,
                        'status': conn.status,
                        'pid': conn.pid
                    })
        
        except Exception as e:
            logger.error(f"Error capturing connections: {e}")
        
        return connections
    
    def _get_network_interfaces(self) -> Dict:
        """Get network interface information"""
        interfaces = {}
        
        try:
            addrs = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
            
            for interface_name, addr_list in addrs.items():
                interfaces[interface_name] = {
                    'addresses': [],
                    'is_up': stats[interface_name].isup if interface_name in stats else False
                }
                
                for addr in addr_list:
                    if hasattr(addr.family, 'name') and addr.family.name in ('AF_INET', 'AF_INET6'):
                        interfaces[interface_name]['addresses'].append({
                            'family': addr.family.name,
                            'address': addr.address,
                            'netmask': addr.netmask
                        })
        
        except Exception as e:
            logger.error(f"Error capturing network interfaces: {e}")
        
        return interfaces
    
    # ============================================================
    # FILES & CONFIGS
    # ============================================================
    
    def _capture_files(self) -> Dict:
        """Capture all monitored config files"""
        logger.debug("Capturing config files...")
        
        files = {}
        
        # Get paths to monitor
        paths = self.config['monitor_paths'].get(self.platform, [])
        
        for path_str in paths:
            path = Path(path_str)
            
            if not path.exists():
                logger.debug(f"Path does not exist: {path}")
                continue
            
            if path.is_file():
                # Single file
                file_info = self._get_file_info(path)
                if file_info:
                    files[str(path)] = file_info
            
            elif path.is_dir():
                # Directory - scan recursively
                try:
                    for file_path in path.rglob('*'):
                        if file_path.is_file():
                            # Skip very large files
                            if file_path.stat().st_size > 10 * 1024 * 1024:  # 10MB
                                continue
                            
                            file_info = self._get_file_info(file_path)
                            if file_info:
                                files[str(file_path)] = file_info
                
                except PermissionError:
                    logger.warning(f"Permission denied: {path}")
                except Exception as e:
                    logger.error(f"Error scanning {path}: {e}")
        
        return files
    
    def _get_file_info(self, path: Path) -> Optional[Dict]:
        """Get information about a single file"""
        try:
            stat = path.stat()
            
            # Read content if text file
            content = None
            file_hash = None
            
            try:
                # Try to read as text
                content = path.read_text(encoding='utf-8')
                file_hash = hashlib.sha256(content.encode()).hexdigest()
            except (UnicodeDecodeError, PermissionError):
                # Binary file or no permission - just compute hash of bytes
                try:
                    file_bytes = path.read_bytes()
                    file_hash = hashlib.sha256(file_bytes).hexdigest()
                except:
                    pass
            
            return {
                'path': str(path),
                'size': stat.st_size,
                'modified_time': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                'permissions': oct(stat.st_mode)[-3:],
                'owner_uid': stat.st_uid if hasattr(stat, 'st_uid') else None,
                'group_gid': stat.st_gid if hasattr(stat, 'st_gid') else None,
                'content': content,  # None for binary files
                'hash': file_hash,
                'is_symlink': path.is_symlink()
            }
        
        except Exception as e:
            logger.error(f"Error reading {path}: {e}")
            return None
    
    # ============================================================
    # PACKAGES
    # ============================================================
    
    def _capture_packages(self) -> Dict:
        """Capture installed packages"""
        logger.debug("Capturing packages...")
        
        if self.platform == 'linux':
            return self._capture_packages_linux()
        elif self.platform == 'windows':
            return self._capture_packages_windows()
        else:
            return {}
    
    def _capture_packages_linux(self) -> Dict:
        """Capture installed packages on Linux"""
        packages = {}
        
        # Try dpkg (Debian/Ubuntu)
        try:
            result = subprocess.run(
                ['dpkg', '-l'],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if line.startswith('ii'):
                        parts = line.split()
                        if len(parts) >= 3:
                            pkg_name = parts[1]
                            version = parts[2]
                            
                            # Filter if configured
                            if self.config.get('service_filters'):
                                if not any(f in pkg_name.lower() 
                                         for f in self.config['service_filters']):
                                    continue
                            
                            packages[pkg_name] = {
                                'version': version,
                                'manager': 'dpkg'
                            }
        except FileNotFoundError:
            logger.debug("dpkg not found")
        except Exception as e:
            logger.error(f"Error with dpkg: {e}")
        
        # Try rpm (RedHat/CentOS)
        if not packages:
            try:
                result = subprocess.run(
                    ['rpm', '-qa', '--queryformat', '%{NAME} %{VERSION}-%{RELEASE}\n'],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if result.returncode == 0:
                    for line in result.stdout.split('\n'):
                        parts = line.split()
                        if len(parts) >= 2:
                            pkg_name = parts[0]
                            version = parts[1]
                            
                            if self.config.get('service_filters'):
                                if not any(f in pkg_name.lower() 
                                         for f in self.config['service_filters']):
                                    continue
                            
                            packages[pkg_name] = {
                                'version': version,
                                'manager': 'rpm'
                            }
            except FileNotFoundError:
                logger.debug("rpm not found")
            except Exception as e:
                logger.error(f"Error with rpm: {e}")
        
        return packages
    
    def _capture_packages_windows(self) -> Dict:
        """Capture installed programs on Windows"""
        packages = {}
        
        try:
            # Query Windows Registry for installed programs
            result = subprocess.run(
                ['powershell', '-Command',
                 'Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | Select-Object DisplayName, DisplayVersion | Where-Object {$_.DisplayName} | ConvertTo-Json'],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            if result.returncode == 0 and result.stdout.strip():
                programs = json.loads(result.stdout)
                
                # Handle single program or list
                if not isinstance(programs, list):
                    programs = [programs]
                
                for prog in programs:
                    name = prog.get('DisplayName', '')
                    version = prog.get('DisplayVersion', 'unknown')
                    
                    if name and self.config.get('service_filters'):
                        if any(f in name.lower() for f in self.config['service_filters']):
                            packages[name] = {
                                'version': version,
                                'manager': 'registry'
                            }
        
        except Exception as e:
            logger.error(f"Error capturing Windows packages: {e}")
        
        return packages
    
    # ============================================================
    # PROCESSES
    # ============================================================
    
    def _capture_processes(self) -> List[Dict]:
        """Capture running processes"""
        if not self.config.get('capture_processes', True):
            return []
        
        logger.debug("Capturing processes...")
        
        processes = []
        
        try:
            for proc in psutil.process_iter(['pid', 'name', 'username', 'cpu_percent', 'memory_percent']):
                try:
                    pinfo = proc.info
                    
                    # Filter by configured services
                    if self.config.get('service_filters'):
                        if not any(f in pinfo['name'].lower() 
                                 for f in self.config['service_filters']):
                            continue
                    
                    processes.append({
                        'pid': pinfo['pid'],
                        'name': pinfo['name'],
                        'username': pinfo['username'],
                        'cpu_percent': pinfo['cpu_percent'],
                        'memory_percent': pinfo['memory_percent']
                    })
                
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
        
        except Exception as e:
            logger.error(f"Error capturing processes: {e}")
        
        return processes[:100]  # Limit to top 100
    
    # ============================================================
    # ENVIRONMENT
    # ============================================================
    
    def _capture_environment(self) -> Dict:
        """Capture environment variables and user info"""
        logger.debug("Capturing environment...")
        
        env = {
            'variables': {},
            'mounts': []
        }
        
        # Environment variables (filter sensitive ones)
        sensitive_keys = ['password', 'secret', 'key', 'token', 'api']
        
        for key, value in os.environ.items():
            # Skip sensitive variables
            if any(s in key.lower() for s in sensitive_keys):
                env['variables'][key] = '***REDACTED***'
            else:
                env['variables'][key] = value
        
        # Mounted filesystems
        try:
            for partition in psutil.disk_partitions():
                env['mounts'].append({
                    'device': partition.device,
                    'mountpoint': partition.mountpoint,
                    'fstype': partition.fstype,
                    'opts': partition.opts
                })
        except Exception as e:
            logger.error(f"Error capturing mounts: {e}")
        
        return env
    
    # ============================================================
    # SECURITY STATE
    # ============================================================
    
    def _capture_security(self) -> Dict:
        """Capture security-related state"""
        logger.debug("Capturing security state...")
        
        security = {
            'firewall': self._get_firewall_status(),
            'antivirus': self._get_antivirus_status(),
            'users': self._get_user_accounts(),
            'security_policies': self._get_security_policies(),
            'open_ports_security': self._analyze_port_security()
        }
        
        return security
    
    def _get_firewall_status(self) -> Dict:
        """Get firewall status"""
        firewall = {}
        
        try:
            if self.platform == 'windows':
                # Windows Firewall
                result = subprocess.run(
                    ['powershell', '-Command',
                     'Get-NetFirewallProfile | Select-Object Name, Enabled | ConvertTo-Json'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0 and result.stdout.strip():
                    profiles = json.loads(result.stdout)
                    if not isinstance(profiles, list):
                        profiles = [profiles]
                    
                    for profile in profiles:
                        firewall[profile.get('Name', 'Unknown')] = {
                            'enabled': profile.get('Enabled', False)
                        }
            
            elif self.platform == 'linux':
                # Try ufw first
                try:
                    result = subprocess.run(
                        ['ufw', 'status'],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    
                    if result.returncode == 0:
                        status = 'active' if 'Status: active' in result.stdout else 'inactive'
                        firewall['ufw'] = {'status': status}
                except FileNotFoundError:
                    pass
                
                # Try firewalld
                try:
                    result = subprocess.run(
                        ['firewall-cmd', '--state'],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    
                    if result.returncode == 0:
                        firewall['firewalld'] = {'status': result.stdout.strip()}
                except FileNotFoundError:
                    pass
                
                # Try iptables
                try:
                    result = subprocess.run(
                        ['iptables', '-L', '-n'],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    
                    if result.returncode == 0:
                        rule_count = len([l for l in result.stdout.split('\n') if l.strip() and not l.startswith('Chain') and not l.startswith('target')])
                        firewall['iptables'] = {
                            'rules_count': rule_count,
                            'configured': rule_count > 0
                        }
                except FileNotFoundError:
                    pass
        
        except Exception as e:
            logger.error(f"Error capturing firewall status: {e}")
        
        return firewall
    
    def _get_antivirus_status(self) -> Dict:
        """Get antivirus/security software status"""
        antivirus = {}
        
        try:
            if self.platform == 'windows':
                # Windows Defender
                result = subprocess.run(
                    ['powershell', '-Command',
                     'Get-MpComputerStatus | Select-Object AntivirusEnabled, RealTimeProtectionEnabled, IoavProtectionEnabled | ConvertTo-Json'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0 and result.stdout.strip():
                    try:
                        defender_status = json.loads(result.stdout)
                        antivirus['windows_defender'] = {
                            'antivirus_enabled': defender_status.get('AntivirusEnabled', False),
                            'realtime_protection': defender_status.get('RealTimeProtectionEnabled', False),
                            'ioav_protection': defender_status.get('IoavProtectionEnabled', False)
                        }
                    except json.JSONDecodeError:
                        pass
            
            elif self.platform == 'linux':
                # Check for common Linux AV
                av_tools = ['clamav', 'rkhunter', 'chkrootkit']
                
                for tool in av_tools:
                    try:
                        result = subprocess.run(
                            ['which', tool],
                            capture_output=True,
                            text=True,
                            timeout=2
                        )
                        
                        if result.returncode == 0:
                            antivirus[tool] = {'installed': True}
                    except:
                        pass
        
        except Exception as e:
            logger.error(f"Error capturing antivirus status: {e}")
        
        return antivirus
    
    def _get_user_accounts(self) -> List[Dict]:
        """Get user account information"""
        users = []
        
        try:
            if self.platform == 'windows':
                result = subprocess.run(
                    ['powershell', '-Command',
                     'Get-LocalUser | Select-Object Name, Enabled, LastLogon, PasswordRequired | ConvertTo-Json'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0 and result.stdout.strip():
                    user_list = json.loads(result.stdout)
                    if not isinstance(user_list, list):
                        user_list = [user_list]
                    
                    for user in user_list:
                        users.append({
                            'name': user.get('Name', ''),
                            'enabled': user.get('Enabled', False),
                            'last_logon': user.get('LastLogon', 'Never'),
                            'password_required': user.get('PasswordRequired', True)
                        })
            
            elif self.platform == 'linux':
                # Read /etc/passwd
                passwd_path = Path('/etc/passwd')
                if passwd_path.exists():
                    for line in passwd_path.read_text().split('\n'):
                        if line.strip() and not line.startswith('#'):
                            parts = line.split(':')
                            if len(parts) >= 7:
                                uid = int(parts[2])
                                # Only include human users (UID >= 1000)
                                if uid >= 1000 or uid == 0:
                                    users.append({
                                        'name': parts[0],
                                        'uid': uid,
                                        'home': parts[5],
                                        'shell': parts[6]
                                    })
        
        except Exception as e:
            logger.error(f"Error capturing user accounts: {e}")
        
        return users
    
    def _get_security_policies(self) -> Dict:
        """Get security policies and settings"""
        policies = {}
        
        try:
            if self.platform == 'windows':
                # Get security policies
                result = subprocess.run(
                    ['powershell', '-Command',
                     'Get-ExecutionPolicy'],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    policies['execution_policy'] = result.stdout.strip()
                
                # Check UAC status
                result = subprocess.run(
                    ['powershell', '-Command',
                     'Get-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System" -Name EnableLUA | Select-Object -ExpandProperty EnableLUA'],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    policies['uac_enabled'] = result.stdout.strip() == '1'
            
            elif self.platform == 'linux':
                # Check SELinux
                try:
                    result = subprocess.run(
                        ['getenforce'],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    
                    if result.returncode == 0:
                        policies['selinux'] = result.stdout.strip()
                except FileNotFoundError:
                    pass
                
                # Check AppArmor
                try:
                    result = subprocess.run(
                        ['aa-status'],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    
                    if result.returncode == 0:
                        policies['apparmor'] = 'enabled' if 'profiles are loaded' in result.stdout else 'disabled'
                except FileNotFoundError:
                    pass
                
                # Check sudo configuration
                sudoers_path = Path('/etc/sudoers')
                if sudoers_path.exists():
                    try:
                        policies['sudo_configured'] = True
                    except:
                        pass
        
        except Exception as e:
            logger.error(f"Error capturing security policies: {e}")
        
        return policies
    
    def _analyze_port_security(self) -> Dict:
        """Analyze open ports for security concerns"""
        analysis = {
            'public_ports': [],
            'well_known_services': [],
            'security_warnings': []
        }
        
        try:
            connections = psutil.net_connections(kind='inet')
            
            for conn in connections:
                if conn.status == 'LISTEN':
                    port = conn.laddr.port
                    address = conn.laddr.ip
                    
                    # Check if bound to all interfaces
                    if address in ['0.0.0.0', '::']:
                        analysis['public_ports'].append({
                            'port': port,
                            'address': address
                        })
                    
                    # Check for well-known service ports
                    well_known = {
                        22: 'SSH',
                        80: 'HTTP',
                        443: 'HTTPS',
                        3306: 'MySQL',
                        5432: 'PostgreSQL',
                        27017: 'MongoDB',
                        6379: 'Redis'
                    }
                    
                    if port in well_known:
                        analysis['well_known_services'].append({
                            'port': port,
                            'service': well_known[port],
                            'public': address in ['0.0.0.0', '::']
                        })
                    
                    # Security warnings for common misconfigurations
                    if port < 1024 and address in ['0.0.0.0', '::']:
                        analysis['security_warnings'].append(
                            f"Privileged port {port} exposed publicly"
                        )
        
        except Exception as e:
            logger.error(f"Error analyzing port security: {e}")
        
        return analysis
    
    # ============================================================
    # LOGS
    # ============================================================
    
    def _capture_logs(self) -> Dict:
        """Capture recent log entries"""
        logger.debug("Capturing logs...")
        
        logs = {}
        log_lines = self.config.get('log_lines', 100)
        
        if self.platform == 'linux':
            # Systemd journal
            try:
                result = subprocess.run(
                    ['journalctl', '-n', str(log_lines), '--no-pager', '-o', 'json'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0:
                    journal_entries = []
                    for line in result.stdout.split('\n'):
                        if line.strip():
                            try:
                                entry = json.loads(line)
                                journal_entries.append({
                                    'timestamp': entry.get('__REALTIME_TIMESTAMP'),
                                    'message': entry.get('MESSAGE'),
                                    'priority': entry.get('PRIORITY'),
                                    'unit': entry.get('_SYSTEMD_UNIT')
                                })
                            except json.JSONDecodeError:
                                pass
                    
                    logs['journal'] = journal_entries
            
            except Exception as e:
                logger.error(f"Error capturing journal: {e}")
            
            # Syslog
            syslog_path = Path('/var/log/syslog')
            if syslog_path.exists():
                try:
                    lines = syslog_path.read_text().split('\n')[-log_lines:]
                    logs['syslog'] = lines
                except Exception as e:
                    logger.error(f"Error reading syslog: {e}")
        
        elif self.platform == 'windows':
            # Windows Event Log
            try:
                result = subprocess.run(
                    ['powershell', '-Command',
                     f'Get-EventLog -LogName System -Newest {log_lines} | Select-Object TimeGenerated, EntryType, Source, Message | ConvertTo-Json'],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if result.returncode == 0 and result.stdout.strip():
                    event_log = json.loads(result.stdout)
                    
                    # Handle single event or list
                    if not isinstance(event_log, list):
                        event_log = [event_log]
                    
                    logs['event_log'] = event_log
            
            except Exception as e:
                logger.error(f"Error capturing Windows Event Log: {e}")
        
        return logs


# ============================================================
# STARTUP INITIALIZATION
# ============================================================

class StartupStateInitializer:
    """
    Initialize system state on application startup.
    
    Coordinates:
    1. Capture full state
    2. Create initial snapshot
    3. Embed in vector DB
    """
    
    def __init__(self, db, vector_store, snapshot_engine):
        self.db = db
        self.vector_store = vector_store
        self.snapshot_engine = snapshot_engine
        self.state_capture = SystemStateCapture()
    
    def initialize(self) -> Dict:
        """
        Perform full initialization on startup.
        
        Returns initialization summary.
        """
        logger.info("="*60)
        logger.info("INITIALIZING SYSTEM STATE")
        logger.info("="*60)
        
        start_time = datetime.now()
        
        # Step 1: Capture full state
        logger.info("Step 1/3: Capturing complete system state...")
        state = self.state_capture.capture_full_state()
        
        # Step 2: Create initial snapshot
        logger.info("Step 2/3: Creating initial snapshot...")
        
        # Import StateObject from object_store
        from ..storage.object_store import StateObject
        
        # Create state objects
        objects = self._format_state_as_objects(state)
        
        # Commit snapshot
        snapshot = self.snapshot_engine.commit(
            objects=objects,
            message="Initial system state on startup",
            metadata={
                'type': 'initial_baseline',
                'platform': state['platform']
            }
        )
        
        # Step 3: Embed in vector DB
        logger.info("Step 3/3: Embedding in vector database...")
        self._embed_initial_state(state)
        
        elapsed = (datetime.now() - start_time).total_seconds()
        
        summary = {
            'initialized_at': start_time.isoformat(),
            'elapsed_seconds': elapsed,
            'snapshot_id': snapshot.snapshot_id,
            'components_captured': {
                'services': len(state.get('services', {})),
                'ports': len(state.get('network', {}).get('listening_ports', {})),
                'files': len(state.get('files', {})),
                'packages': len(state.get('packages', {})),
                'processes': len(state.get('processes', [])),
                'users': len(state.get('security', {}).get('users', [])),
                'env_vars': len(state.get('environment', {}).get('variables', {}))
            },
            'system_info': state.get('system_info', {})
        }
        
        logger.info("="*60)
        logger.info(f"INITIALIZATION COMPLETE ({elapsed:.2f}s)")
        logger.info(f"Snapshot: {snapshot.snapshot_id[:16]}")
        logger.info(f"Services: {summary['components_captured']['services']}")
        logger.info(f"Ports: {summary['components_captured']['ports']}")
        logger.info(f"Files: {summary['components_captured']['files']}")
        logger.info(f"Users: {summary['components_captured']['users']}")
        logger.info(f"Environment variables: {summary['components_captured']['env_vars']}")
        logger.info("="*60)
        
        return summary
    
    def _format_state_as_objects(self, state: Dict) -> List:
        """Convert state to snapshot objects"""
        from ..storage.object_store import StateObject
        
        objects = []
        
        # Create a single large object with all state
        objects.append(StateObject(
            obj_type='system_state',
            source='startup_capture',
            data=state
        ))
        
        return objects
    
    def _embed_initial_state(self, state: Dict):
        """Embed initial state in vector database"""
        # Format state for embedding
        changes = self._format_state_for_embedding(state)
        
        # Embed and store
        if changes:
            self.vector_store.add_changes(changes)
    
    def _format_state_for_embedding(self, state: Dict) -> List[Dict]:
        """Convert state to embeddable change descriptions"""
        changes = []
        
        # Services
        for service, data in state.get('services', {}).items():
            changes.append({
                'id': f"init_service_{service}",
                'timestamp': state['timestamp'],
                'component': service,
                'category': 'service',
                'change_type': 'initial_state',
                'details': f"Service {service} is {data.get('status', 'unknown')}",
                'data': json.dumps(data)
            })
        
        # Ports
        for port, data in state.get('network', {}).get('listening_ports', {}).items():
            changes.append({
                'id': f"init_port_{port}",
                'timestamp': state['timestamp'],
                'component': f"port_{port}",
                'category': 'network',
                'change_type': 'initial_state',
                'details': f"Port {port} is used by {data.get('process', 'unknown')}",
                'data': json.dumps(data)
            })
        
        # Files (limit to avoid too many entries)
        for file_path, data in list(state.get('files', {}).items())[:50]:
            changes.append({
                'id': f"init_file_{hashlib.md5(file_path.encode()).hexdigest()[:8]}",
                'timestamp': state['timestamp'],
                'component': Path(file_path).name,
                'category': 'file',
                'change_type': 'initial_state',
                'details': f"Config file {file_path} exists with hash {data.get('hash', '')[:8]}",
                'data': json.dumps({'path': file_path, 'hash': data.get('hash')})
            })
        
        return changes
