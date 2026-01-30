"""
System State Capture - Real-time system state in JSON format.
Captures current state for RAG to prioritize over history.
"""

import logging
import json
import psutil
import platform
from datetime import datetime
from typing import Dict, List, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class SystemStateCapture:
    """Captures current system state in structured JSON format."""
    
    def __init__(self, state_file: str = None):
        self.platform = platform.system().lower()
        # Default state file location
        if state_file is None:
            state_file = Path(__file__).parent.parent.parent / 'data' / 'current_system_state.json'
        self.state_file = Path(state_file)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
    
    def get_current_state(self, save_to_file: bool = True) -> Dict:
        """
        Get current system state as JSON.
        
        Args:
            save_to_file: Whether to save state to JSON file
        
        Returns:
            Dict with current system metrics and status
        """
        try:
            state = {
                'timestamp': datetime.now().isoformat(),
                'platform': self.platform,
                'cpu': self._get_cpu_state(),
                'memory': self._get_memory_state(),
                'disk': self._get_disk_state(),
                'network': self._get_network_state(),
                'processes': self._get_top_processes(limit=10),
                'services': self._get_services_state(),
            }
            
            # Save to file for transparency
            if save_to_file:
                try:
                    with open(self.state_file, 'w') as f:
                        json.dump(state, f, indent=2)
                    logger.info(f"Saved current state to {self.state_file}")
                except Exception as e:
                    logger.warning(f"Failed to save state to file: {e}")
            
            return state
            
        except Exception as e:
            logger.error(f"Error capturing system state: {e}")
            return {
                'timestamp': datetime.now().isoformat(),
                'error': str(e)
            }
    
    def _get_cpu_state(self) -> Dict:
        """Get CPU usage."""
        try:
            return {
                'usage_percent': psutil.cpu_percent(interval=0.1),
                'count': psutil.cpu_count(),
                'load_average': list(psutil.getloadavg()) if hasattr(psutil, 'getloadavg') else None
            }
        except Exception as e:
            logger.error(f"Error getting CPU state: {e}")
            return {'error': str(e)}
    
    def _get_memory_state(self) -> Dict:
        """Get memory usage."""
        try:
            mem = psutil.virtual_memory()
            return {
                'total_mb': mem.total // (1024 * 1024),
                'available_mb': mem.available // (1024 * 1024),
                'used_mb': mem.used // (1024 * 1024),
                'usage_percent': mem.percent
            }
        except Exception as e:
            logger.error(f"Error getting memory state: {e}")
            return {'error': str(e)}
    
    def _get_disk_state(self) -> List[Dict]:
        """Get disk usage."""
        try:
            disks = []
            for partition in psutil.disk_partitions():
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    disks.append({
                        'device': partition.device,
                        'mountpoint': partition.mountpoint,
                        'fstype': partition.fstype,
                        'total_gb': usage.total // (1024**3),
                        'used_gb': usage.used // (1024**3),
                        'free_gb': usage.free // (1024**3),
                        'usage_percent': usage.percent
                    })
                except:
                    continue
            return disks
        except Exception as e:
            logger.error(f"Error getting disk state: {e}")
            return []
    
    def _get_network_state(self) -> Dict:
        """Get network statistics."""
        try:
            net_io = psutil.net_io_counters()
            return {
                'bytes_sent_mb': net_io.bytes_sent // (1024 * 1024),
                'bytes_recv_mb': net_io.bytes_recv // (1024 * 1024),
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv,
                'errors_in': net_io.errin,
                'errors_out': net_io.errout,
                'drops_in': net_io.dropin,
                'drops_out': net_io.dropout
            }
        except Exception as e:
            logger.error(f"Error getting network state: {e}")
            return {'error': str(e)}
    
    def _get_top_processes(self, limit: int = 10) -> List[Dict]:
        """Get top processes by CPU and memory."""
        try:
            processes = []
            for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'status']):
                try:
                    info = proc.info
                    processes.append({
                        'pid': info['pid'],
                        'name': info['name'],
                        'cpu_percent': info['cpu_percent'],
                        'memory_percent': round(info['memory_percent'], 2),
                        'status': info['status']
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            
            # Sort by CPU usage
            processes.sort(key=lambda x: x.get('cpu_percent', 0), reverse=True)
            return processes[:limit]
            
        except Exception as e:
            logger.error(f"Error getting processes: {e}")
            return []
    
    def _get_services_state(self) -> List[Dict]:
        """Get running services (platform-specific)."""
        try:
            if self.platform == 'windows':
                return self._get_windows_services()
            elif self.platform in ('linux', 'darwin'):
                return self._get_systemd_services()
            else:
                return []
        except Exception as e:
            logger.error(f"Error getting services: {e}")
            return []
    
    def _get_windows_services(self) -> List[Dict]:
        """Get Windows services."""
        try:
            import subprocess
            result = subprocess.run(
                ['powershell', '-Command', 
                 'Get-Service | Where-Object {$_.Status -eq "Running"} | Select-Object -First 20 Name,Status,DisplayName | ConvertTo-Json'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0:
                services = json.loads(result.stdout)
                if isinstance(services, dict):
                    services = [services]
                
                return [{
                    'name': s.get('Name'),
                    'status': s.get('Status'),
                    'display_name': s.get('DisplayName')
                } for s in services]
            
            return []
            
        except Exception as e:
            logger.error(f"Error getting Windows services: {e}")
            return []
    
    def _get_systemd_services(self) -> List[Dict]:
        """Get systemd services (Linux)."""
        try:
            import subprocess
            result = subprocess.run(
                ['systemctl', 'list-units', '--type=service', '--state=running', '--no-pager', '--no-legend'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0:
                services = []
                for line in result.stdout.strip().split('\n')[:20]:
                    if line:
                        parts = line.split()
                        if len(parts) >= 4:
                            services.append({
                                'name': parts[0],
                                'status': parts[2],
                                'description': ' '.join(parts[3:])
                            })
                return services
            
            return []
            
        except Exception as e:
            logger.error(f"Error getting systemd services: {e}")
            return []
    
    def format_for_llm(self, state: Dict) -> str:
        """
        Format system state as readable text for LLM.
        
        Args:
            state: System state dict
        
        Returns:
            Formatted string for LLM context
        """
        lines = [
            "=== CURRENT SYSTEM STATE ===",
            f"Timestamp: {state.get('timestamp', 'unknown')}",
            f"Platform: {state.get('platform', 'unknown')}",
            ""
        ]
        
        # CPU
        cpu = state.get('cpu', {})
        if cpu and 'error' not in cpu:
            lines.append(f"CPU: {cpu.get('usage_percent', 0):.1f}% usage ({cpu.get('count', 0)} cores)")
        
        # Memory
        mem = state.get('memory', {})
        if mem and 'error' not in mem:
            lines.append(f"Memory: {mem.get('usage_percent', 0):.1f}% ({mem.get('used_mb', 0)} MB / {mem.get('total_mb', 0)} MB)")
        
        # Disk
        disks = state.get('disk', [])
        if disks:
            lines.append("\nDisk Usage:")
            for disk in disks[:3]:
                lines.append(f"  {disk['mountpoint']}: {disk['usage_percent']:.1f}% ({disk['free_gb']} GB free)")
        
        # Network
        net = state.get('network', {})
        if net and 'error' not in net:
            lines.append(f"\nNetwork: {net.get('bytes_sent_mb', 0)} MB sent, {net.get('bytes_recv_mb', 0)} MB received")
            if net.get('errors_in', 0) > 0 or net.get('errors_out', 0) > 0:
                lines.append(f"  ⚠️ Network errors: {net.get('errors_in', 0)} in, {net.get('errors_out', 0)} out")
        
        # Top processes
        processes = state.get('processes', [])
        if processes:
            lines.append("\nTop Processes:")
            for proc in processes[:5]:
                lines.append(f"  {proc['name']} (PID {proc['pid']}): CPU {proc['cpu_percent']:.1f}%, MEM {proc['memory_percent']:.1f}%")
        
        # Services
        services = state.get('services', [])
        if services:
            lines.append(f"\nRunning Services: {len(services)} active")
            for svc in services[:5]:
                lines.append(f"  - {svc.get('name', 'unknown')}")
        
        return '\n'.join(lines)
