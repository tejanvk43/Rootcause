#!/usr/bin/env python3
"""
CLI tool for SystemStateRAG.

Provides command-line access to system state and database queries.
"""

import argparse
import sys
import json
from pathlib import Path
from datetime import datetime

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.storage.database import Database
from src.utils.config import Config


def show_baseline(args):
    """Show the initial system state captured on startup"""
    config = Config()
    db = Database(config.database_path)
    
    # Get first snapshot from snapshot engine
    from src.core.snapshot_engine import SnapshotEngine
    from src.storage.object_store import ObjectStore
    
    # Initialize object store and snapshot engine
    object_store_path = config.database_path.parent / 'objects'
    object_store = ObjectStore(object_store_path)
    snapshot_engine = SnapshotEngine(config.database_path, object_store)
    
    snapshots = snapshot_engine.log(limit=1)
    
    if not snapshots:
        print("No baseline state found. Run the app to capture initial state.")
        print(f"  python main.py")
        return
    
    baseline = snapshots[0]
    
    print(f"\n{'='*60}")
    print(f"BASELINE SYSTEM STATE")
    print(f"{'='*60}")
    print(f"Captured: {baseline.timestamp}")
    print(f"Snapshot: {baseline.snapshot_id[:16]}...")
    print(f"Message: {baseline.message}")
    
    # Get snapshot objects to extract state data
    objects = snapshot_engine.get_snapshot_objects(baseline.snapshot_id)
    
    if objects:
        # Parse the system state from the first object
        for obj in objects:
            if obj.type == 'system_state':
                try:
                    state = obj.data  # Already a dict
                    
                    print(f"\n{'-'*60}")
                    print(f"SYSTEM INFO:")
                    print(f"{'-'*60}")
                    
                    sys_info = state.get('system_info', {})
                    
                    print(f"OS: {sys_info.get('os')} {sys_info.get('os_release')}")
                    print(f"Version: {sys_info.get('os_version')}")
                    print(f"Hostname: {sys_info.get('hostname')}")
                    print(f"Architecture: {sys_info.get('architecture')}")
                    print(f"CPU: {sys_info.get('cpu_count')} cores ({sys_info.get('cpu_count_logical')} logical)")
                    print(f"Memory: {sys_info.get('memory_total_gb')} GB (available: {sys_info.get('memory_available_gb')} GB)")
                    print(f"Disk: {sys_info.get('disk_total_gb')} GB (free: {sys_info.get('disk_free_gb')} GB)")
                    print(f"Uptime: {sys_info.get('uptime_human')}")
                    
                    print(f"\n{'-'*60}")
                    services_count = len(state.get('services', {}))
                    print(f"SERVICES ({services_count} total):")
                    print(f"{'-'*60}")
                    
                    for service, data in list(state.get('services', {}).items())[:10]:
                        status = data.get('status', 'unknown')
                        status_symbol = "✓" if status == 'running' else "✗"
                        print(f"{status_symbol} {service:30} {status}")
                    
                    if services_count > 10:
                        print(f"... and {services_count - 10} more")
                    
                    print(f"\n{'-'*60}")
                    ports = state.get('network', {}).get('listening_ports', {})
                    print(f"NETWORK PORTS ({len(ports)} listening):")
                    print(f"{'-'*60}")
                    
                    for port, data in list(ports.items())[:10]:
                        print(f"Port {port:6} -> {data.get('process', 'unknown')} (PID: {data.get('pid', 'N/A')})")
                    
                    if len(ports) > 10:
                        print(f"... and {len(ports) - 10} more")
                    
                    print(f"\n{'-'*60}")
                    files = state.get('files', {})
                    print(f"CONFIG FILES ({len(files)} monitored):")
                    print(f"{'-'*60}")
                    
                    for file_path, data in list(files.items())[:5]:
                        size_kb = data.get('size', 0) / 1024
                        print(f"{Path(file_path).name:40} ({size_kb:.1f} KB)")
                    
                    if len(files) > 5:
                        print(f"... and {len(files) - 5} more")
                    
                    print(f"\n{'-'*60}")
                    packages = state.get('packages', {})
                    print(f"PACKAGES ({len(packages)} installed):")
                    print(f"{'-'*60}")
                    
                    for pkg_name, data in list(packages.items())[:5]:
                        version = data.get('version', 'unknown')
                        print(f"{pkg_name:40} {version}")
                    
                    if len(packages) > 5:
                        print(f"... and {len(packages) - 5} more")
                    
                    print(f"\n{'-'*60}")
                    security = state.get('security', {})
                    users = security.get('users', [])
                    print(f"SECURITY ({len(users)} users):")
                    print(f"{'-'*60}")
                    
                    # Firewall status
                    firewall = security.get('firewall', {})
                    if firewall:
                        print("Firewall:")
                        for name, data in firewall.items():
                            status = "✓ Enabled" if data.get('enabled') or data.get('status') == 'active' else "✗ Disabled"
                            print(f"  {name}: {status}")
                    
                    # Antivirus status
                    antivirus = security.get('antivirus', {})
                    if antivirus:
                        print("Antivirus:")
                        for name, data in antivirus.items():
                            if 'realtime_protection' in data:
                                status = "✓ Active" if data.get('realtime_protection') else "✗ Inactive"
                                print(f"  {name}: {status}")
                            elif 'installed' in data:
                                print(f"  {name}: Installed")
                    
                    # User accounts
                    print(f"\nUser Accounts: {len(users)}")
                    for user in users[:5]:
                        name = user.get('name', 'unknown')
                        enabled = user.get('enabled', user.get('uid') is not None)
                        status = "✓" if enabled else "✗"
                        print(f"  {status} {name}")
                    
                    # Security warnings
                    port_security = security.get('open_ports_security', {})
                    warnings = port_security.get('security_warnings', [])
                    if warnings:
                        print(f"\n⚠ Security Warnings: {len(warnings)}")
                        for warning in warnings[:5]:
                            print(f"  - {warning}")
                    
                    print(f"\n{'-'*60}")
                    env_vars = state.get('environment', {}).get('variables', {})
                    print(f"ENVIRONMENT ({len(env_vars)} variables):")
                    print(f"{'-'*60}")
                    important_vars = ['PATH', 'JAVA_HOME', 'PYTHON_HOME', 'NODE_ENV', 'DATABASE_URL']
                    for var in important_vars:
                        if var in env_vars:
                            value = env_vars[var]
                            if len(value) > 50:
                                value = value[:47] + '...'
                            print(f"{var}: {value}")
                    
                    if args.verbose:
                        print(f"\n{'-'*60}")
                        print(f"PROCESSES ({len(state.get('processes', []))} monitored):")
                        print(f"{'-'*60}")
                        
                        for proc in state.get('processes', [])[:10]:
                            cpu = proc.get('cpu_percent', 0)
                            mem = proc.get('memory_percent', 0)
                            print(f"PID {proc.get('pid', 'N/A'):6} | {proc.get('name', 'unknown'):20} | CPU: {cpu:5.1f}% | Mem: {mem:5.1f}%")
                    
                except Exception as e:
                    print(f"\nError parsing state data: {e}")
                break
    
    print(f"\n{'='*60}\n")


def show_stats(args):
    """Show database statistics"""
    config = Config()
    db = Database(config.database_path)
    
    stats = db.get_stats()
    
    print(f"\n{'='*60}")
    print(f"DATABASE STATISTICS")
    print(f"{'='*60}")
    print(f"Total changes: {stats.get('total_changes', 0)}")
    print(f"Indexed changes: {stats.get('indexed_changes', 0)}")
    print(f"Unindexed changes: {stats.get('unindexed_changes', 0)}")
    print(f"{'='*60}\n")


def export_baseline(args):
    """Export baseline state to JSON file"""
    config = Config()
    
    from src.core.snapshot_engine import SnapshotEngine
    from src.storage.object_store import ObjectStore
    
    # Initialize object store and snapshot engine
    object_store_path = config.database_path.parent / 'objects'
    object_store = ObjectStore(object_store_path)
    snapshot_engine = SnapshotEngine(config.database_path, object_store)
    
    snapshots = snapshot_engine.log(limit=1)
    
    if not snapshots:
        print("No baseline state found.")
        return
    
    baseline = snapshots[0]
    objects = snapshot_engine.get_snapshot_objects(baseline.snapshot_id)
    
    if objects:
        for obj in objects:
            if obj.type == 'system_state':
                state = obj.data  # Already a dict
                
                output_file = args.output or f"baseline_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                
                with open(output_file, 'w') as f:
                    json.dump(state, f, indent=2)
                
                print(f"\nBaseline state exported to: {output_file}")
                print(f"Size: {Path(output_file).stat().st_size / 1024:.1f} KB\n")
                break


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description='SystemStateRAG CLI - Query and manage system state'
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # show-baseline command
    baseline_parser = subparsers.add_parser(
        'show-baseline',
        help='Show the initial system state captured on startup'
    )
    baseline_parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Show detailed information including processes'
    )
    baseline_parser.set_defaults(func=show_baseline)
    
    # stats command
    stats_parser = subparsers.add_parser(
        'stats',
        help='Show database statistics'
    )
    stats_parser.set_defaults(func=show_stats)
    
    # export-baseline command
    export_parser = subparsers.add_parser(
        'export-baseline',
        help='Export baseline state to JSON file'
    )
    export_parser.add_argument(
        '-o', '--output',
        help='Output file path (default: baseline_TIMESTAMP.json)'
    )
    export_parser.set_defaults(func=export_baseline)
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Execute the command
    args.func(args)


if __name__ == '__main__':
    main()
