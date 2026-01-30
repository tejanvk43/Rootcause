#!/usr/bin/env python3
"""
SystemStateVCS CLI - Git-like commands for infrastructure state.

Commands:
    systemstate log             Show snapshot history
    systemstate diff A B        Compare two snapshots
    systemstate show <hash>     Show object or snapshot details
    systemstate commit -m "msg" Create new snapshot from current state
    systemstate status          Show current state summary

This CLI is a thin wrapper - NO business logic here.
All work is delegated to the core engines.
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import click

# Resolve paths
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.utils.config import Config
from src.storage.object_store import (
    ObjectStore, StateObject, ObjectType,
    create_file_object, create_service_object, create_port_object
)
from src.core.snapshot_engine import SnapshotEngine
from src.core.diff_engine import DiffEngine


def get_engines():
    """Initialize and return the engines."""
    config = Config()
    config.ensure_directories()
    
    store_path = Path(config.vector_db_path).parent / "objects"
    db_path = config.database_path.replace('.db', '_snapshots.db')
    
    object_store = ObjectStore(store_path)
    snapshot_engine = SnapshotEngine(db_path, object_store)
    diff_engine = DiffEngine(snapshot_engine, object_store)
    
    return object_store, snapshot_engine, diff_engine


@click.group()
@click.version_option(version='0.1.0', prog_name='systemstate')
def cli():
    """
    SystemStateVCS - Git-like Version Control for Infrastructure
    
    Track, diff, and manage system state with content-addressed snapshots.
    """
    pass


@cli.command()
@click.option('-n', '--limit', default=10, help='Number of snapshots to show')
@click.option('--oneline', is_flag=True, help='Show compact output')
def log(limit: int, oneline: bool):
    """Show snapshot history."""
    _, snapshot_engine, _ = get_engines()
    
    snapshots = snapshot_engine.log(limit=limit)
    
    if not snapshots:
        click.echo("No snapshots yet. Run 'systemstate commit' to create one.")
        return
    
    for snapshot in snapshots:
        if oneline:
            ts = snapshot.timestamp[:19].replace('T', ' ')
            click.echo(f"{click.style(snapshot.snapshot_id[:8], fg='yellow')} {ts} {snapshot.message}")
        else:
            click.echo(f"commit {click.style(snapshot.snapshot_id, fg='yellow')}")
            if snapshot.parent_id:
                click.echo(f"Parent: {snapshot.parent_id[:8]}")
            click.echo(f"Date:   {snapshot.timestamp}")
            click.echo(f"Objects: {len(snapshot.object_hashes)}")
            click.echo()
            click.echo(f"    {snapshot.message}")
            click.echo()


@cli.command()
@click.argument('snapshot_a', required=False)
@click.argument('snapshot_b', required=False)
@click.option('--stat', is_flag=True, help='Show only statistics')
def diff(snapshot_a: Optional[str], snapshot_b: Optional[str], stat: bool):
    """
    Compare two snapshots.
    
    If no arguments: diff HEAD against its parent.
    If one argument: diff that snapshot against its parent.
    If two arguments: diff A against B.
    """
    _, snapshot_engine, diff_engine = get_engines()
    
    if not snapshot_a and not snapshot_b:
        # Diff HEAD against parent
        head = snapshot_engine.get_head()
        if not head:
            click.echo("No snapshots yet.")
            return
        result = diff_engine.diff_from_parent(head, include_objects=not stat)
    elif snapshot_a and not snapshot_b:
        # Diff given snapshot against parent
        result = diff_engine.diff_from_parent(snapshot_a, include_objects=not stat)
    else:
        # Diff A against B
        result = diff_engine.diff(snapshot_a, snapshot_b, include_objects=not stat)
    
    if stat:
        click.echo(f"  {click.style(str(len(result.added)), fg='green')} added")
        click.echo(f"  {click.style(str(len(result.removed)), fg='red')} removed")
        click.echo(f"  {click.style(str(len(result.modified)), fg='yellow')} modified")
    else:
        click.echo(result.format_summary())
        
        # Show details for modified objects
        if result.modified and not stat:
            click.echo("\nModified details:")
            for change in result.modified:
                click.echo(f"\n  {change.object_type}:{change.source}")
                if change.old_object and change.new_object:
                    old_data = change.old_object.data
                    new_data = change.new_object.data
                    for key in set(old_data.keys()) | set(new_data.keys()):
                        old_val = old_data.get(key)
                        new_val = new_data.get(key)
                        if old_val != new_val:
                            click.echo(f"    {key}: {old_val} → {new_val}")


@cli.command()
@click.argument('object_hash')
@click.option('--json', 'as_json', is_flag=True, help='Output as JSON')
def show(object_hash: str, as_json: bool):
    """Show object or snapshot details."""
    object_store, snapshot_engine, _ = get_engines()
    
    # Try as snapshot first
    snapshot = snapshot_engine.get_snapshot(object_hash)
    if snapshot:
        if as_json:
            click.echo(json.dumps(snapshot.to_dict(), indent=2))
        else:
            click.echo(f"Snapshot: {click.style(snapshot.snapshot_id, fg='yellow')}")
            click.echo(f"Parent:   {snapshot.parent_id[:8] if snapshot.parent_id else 'None'}")
            click.echo(f"Date:     {snapshot.timestamp}")
            click.echo(f"Message:  {snapshot.message}")
            click.echo(f"Objects:  {len(snapshot.object_hashes)}")
            click.echo("\nObject hashes:")
            for h in snapshot.object_hashes[:20]:
                click.echo(f"  {h[:12]}")
            if len(snapshot.object_hashes) > 20:
                click.echo(f"  ... and {len(snapshot.object_hashes) - 20} more")
        return
    
    # Try as object
    obj = object_store.retrieve(object_hash)
    if obj:
        if as_json:
            click.echo(json.dumps(obj.to_dict(), indent=2))
        else:
            click.echo(f"Object: {click.style(obj.hash, fg='cyan')}")
            click.echo(f"Type:   {obj.type}")
            click.echo(f"Source: {obj.source}")
            click.echo(f"Time:   {obj.timestamp}")
            click.echo("\nData:")
            click.echo(json.dumps(obj.data, indent=2))
        return
    
    click.echo(f"Object or snapshot {object_hash} not found.", err=True)
    sys.exit(1)


@cli.command()
@click.option('-m', '--message', required=True, help='Commit message')
@click.option('--dry-run', is_flag=True, help='Show what would be committed')
def commit(message: str, dry_run: bool):
    """Create a new snapshot from current system state."""
    import psutil
    import socket
    
    object_store, snapshot_engine, _ = get_engines()
    
    objects = []
    
    # Collect services
    click.echo("Collecting services...")
    try:
        for proc in psutil.process_iter(['pid', 'name', 'status']):
            try:
                info = proc.info
                obj = create_service_object(
                    service_name=info['name'],
                    status=info['status'],
                    pid=info['pid']
                )
                objects.append(obj)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except Exception as e:
        click.echo(f"Warning: Could not collect services: {e}", err=True)
    
    # Collect listening ports
    click.echo("Collecting ports...")
    try:
        connections = psutil.net_connections(kind='inet')
        seen_ports = set()
        for conn in connections:
            if conn.status == 'LISTEN' and conn.laddr.port not in seen_ports:
                seen_ports.add(conn.laddr.port)
                obj = create_port_object(
                    port=conn.laddr.port,
                    protocol='tcp',
                    state='listening',
                    address=conn.laddr.ip,
                    pid=conn.pid
                )
                objects.append(obj)
    except Exception as e:
        click.echo(f"Warning: Could not collect ports: {e}", err=True)
    
    # Collect monitored config files
    click.echo("Collecting config files...")
    config_paths = [
        '/etc/nginx/nginx.conf',
        '/etc/apache2/apache2.conf',
        '/etc/mysql/my.cnf',
        '/etc/postgresql/postgresql.conf',
        '/etc/hosts',
        '/etc/resolv.conf',
    ]
    
    for cfg_path in config_paths:
        path = Path(cfg_path)
        if path.exists():
            try:
                content = path.read_text()
                import hashlib
                content_hash = hashlib.sha256(content.encode()).hexdigest()
                obj = create_file_object(
                    file_path=cfg_path,
                    content_hash=content_hash,
                    size=len(content)
                )
                objects.append(obj)
            except Exception:
                pass
    
    if dry_run:
        click.echo(f"\nWould commit {len(objects)} objects:")
        by_type = {}
        for obj in objects:
            by_type.setdefault(obj.type, []).append(obj)
        for obj_type, objs in sorted(by_type.items()):
            click.echo(f"  {obj_type}: {len(objs)}")
        return
    
    click.echo(f"\nCreating snapshot with {len(objects)} objects...")
    snapshot = snapshot_engine.commit(objects, message)
    
    click.echo(f"\n{click.style('✓', fg='green')} Created snapshot {click.style(snapshot.snapshot_id[:8], fg='yellow')}")
    click.echo(f"  {len(objects)} objects indexed")


@cli.command()
def status():
    """Show current state summary."""
    object_store, snapshot_engine, diff_engine = get_engines()
    
    head = snapshot_engine.get_head()
    total_snapshots = snapshot_engine.count_snapshots()
    total_objects = object_store.count()
    
    click.echo("SystemStateVCS Status")
    click.echo("=" * 40)
    click.echo(f"Snapshots:  {total_snapshots}")
    click.echo(f"Objects:    {total_objects}")
    
    if head:
        snapshot = snapshot_engine.get_snapshot(head)
        click.echo(f"\nHEAD: {click.style(head[:8], fg='yellow')}")
        click.echo(f"  Date:    {snapshot.timestamp}")
        click.echo(f"  Message: {snapshot.message}")
        click.echo(f"  Objects: {len(snapshot.object_hashes)}")
    else:
        click.echo(f"\nHEAD: {click.style('(none)', fg='red')}")
        click.echo("  No snapshots yet. Run 'systemstate commit -m \"Initial\"' to create one.")


@cli.command('gc')
@click.option('--dry-run', is_flag=True, help='Show what would be deleted')
def garbage_collect(dry_run: bool):
    """Remove unreferenced objects."""
    object_store, snapshot_engine, _ = get_engines()
    
    referenced = snapshot_engine.get_all_referenced_hashes()
    all_objects = set(object_store.list_objects())
    
    unreferenced = all_objects - referenced
    
    if dry_run:
        click.echo(f"Would delete {len(unreferenced)} unreferenced objects")
        for h in list(unreferenced)[:10]:
            click.echo(f"  {h[:12]}")
        if len(unreferenced) > 10:
            click.echo(f"  ... and {len(unreferenced) - 10} more")
    else:
        deleted = object_store.gc_unreferenced(referenced)
        click.echo(f"Deleted {deleted} unreferenced objects")


def main():
    """Entry point."""
    cli()


if __name__ == '__main__':
    main()
