# System State Capture - Documentation

## Overview

The system state capture module provides comprehensive baseline state capture on application startup. This creates a complete snapshot of your system configuration, services, network state, and more.

## Features

### Cross-Platform Support
- **Linux**: systemd services, dpkg/rpm packages, journalctl logs
- **Windows**: Windows Services, registry packages, Event Log

### Captured Information

1. **System Info**
   - OS details (name, version, architecture)
   - Hardware (CPU, memory, disk)
   - Uptime and boot time

2. **Services**
   - All running services (systemd on Linux, Services on Windows)
   - Service status, PIDs, start times
   - Memory usage per service

3. **Network State**
   - Listening ports and processes
   - Active connections
   - Network interfaces and IPs

4. **Configuration Files**
   - Content and SHA-256 hashes
   - File metadata (size, modified time, permissions)
   - Monitored paths (configurable)

5. **Installed Packages**
   - System packages (dpkg, rpm, Windows Registry)
   - Versions and package managers

6. **Running Processes**
   - Filtered by configured services
   - CPU and memory usage
   - User/owner information

7. **Environment**
   - Environment variables (sensitive ones redacted)
   - Mounted filesystems

8. **Recent Logs**
   - Linux: journalctl (last 100 entries)
   - Windows: Event Log (last 100 entries)

## Usage

### Capturing Initial State

On first run:
```bash
python main.py
```

This will:
1. Capture complete system state (5-30 seconds)
2. Create a snapshot in the database
3. Embed state information in vector store
4. Start normal monitoring

### Skipping Initial Capture

For subsequent runs (when baseline already exists):
```bash
python main.py --skip-init
```

### Viewing Baseline State

```bash
# Show summary
python cli.py show-baseline

# Show detailed information (including processes)
python cli.py show-baseline --verbose
```

Example output:
```
============================================================
BASELINE SYSTEM STATE
============================================================
Captured: 2026-01-30T10:15:30
Snapshot: a1b2c3d4e5f6...

------------------------------------------------------------
SYSTEM INFO:
------------------------------------------------------------
OS: Windows 10.0.20348
Hostname: SERVER-01
CPU: 8 cores (16 logical)
Memory: 32.0 GB (available: 24.5 GB)
Uptime: 5d 12h 34m

------------------------------------------------------------
SERVICES (12 total):
------------------------------------------------------------
✓ nginx                         running
✓ mysql                         running
✗ apache2                       inactive
...

------------------------------------------------------------
NETWORK PORTS (5 listening):
------------------------------------------------------------
Port 80     -> nginx (PID: 1234)
Port 3306   -> mysqld (PID: 5678)
...
```

### Exporting Baseline

Export to JSON file:
```bash
# Auto-generate filename
python cli.py export-baseline

# Specify output file
python cli.py export-baseline -o my_baseline.json
```

### Database Statistics

```bash
python cli.py stats
```

## Configuration

### Monitored Paths

Edit in `src/core/state_capture.py` or pass custom config:

```python
config = {
    'monitor_paths': {
        'linux': [
            '/etc/nginx',
            '/etc/apache2',
            '/etc/mysql',
            '/etc/hosts'
        ],
        'windows': [
            'C:\\nginx\\conf',
            'C:\\Apache24\\conf',
            'C:\\ProgramData'
        ]
    }
}
```

### Service Filters

Only capture specific services:
```python
config = {
    'service_filters': [
        'nginx', 'apache', 'mysql', 'postgresql',
        'redis', 'mongodb', 'docker'
    ]
}
```

### Capture Options

```python
config = {
    'capture_logs': True,        # Capture system logs
    'log_lines': 100,            # Number of log lines
    'capture_processes': True,   # Capture process list
    'capture_network': True      # Capture network state
}
```

## Integration with RAG

The captured baseline state is:

1. **Stored in Snapshot Engine**
   - Complete state saved as snapshot objects
   - Retrievable by snapshot ID
   - Versioned for comparison

2. **Embedded in Vector Store**
   - Service states embedded for semantic search
   - Port bindings embedded for troubleshooting
   - Config file references embedded

3. **Available to LLM Reasoning**
   - Used as context for queries
   - Enables "what changed?" queries
   - Powers root cause analysis

### Example Queries

With baseline captured, the AI can answer:

- "What services were running when the system started?"
- "Has nginx configuration changed since startup?"
- "Which ports were bound at initialization?"
- "Show me what changed in the last hour"
- "Was MySQL running at boot time?"

## Performance

### Capture Time
- **Light systems**: 5-10 seconds
- **Heavy systems**: 15-30 seconds
- **Factors**: Number of services, config files, packages

### Storage
- **Database**: 1-5 MB per snapshot
- **Vector Store**: ~100 KB embedded vectors
- **Disk I/O**: Minimal (sequential reads)

### Memory
- **Peak usage**: +50-100 MB during capture
- **Steady state**: No additional overhead

## Platform-Specific Notes

### Linux
- Requires `systemctl` for service info
- Requires `journalctl` for logs (optional)
- May need root for some network info

### Windows
- Requires PowerShell for services
- Uses Event Log for system logs
- May need Administrator for full access

## Troubleshooting

### "Access Denied" Errors
Run with elevated privileges:
- **Linux**: `sudo python main.py`
- **Windows**: Run PowerShell as Administrator

### Slow Capture
Reduce scope in configuration:
```python
config = {
    'service_filters': ['nginx'],  # Only capture nginx
    'capture_logs': False,         # Skip logs
    'log_lines': 50               # Fewer log entries
}
```

### Missing Services
Check filters - services must match filter keywords:
```python
# Add your service to filters
'service_filters': [..., 'myapp', 'myservice']
```

## API Reference

### SystemStateCapture

```python
from src.core.state_capture import SystemStateCapture

# Initialize
capture = SystemStateCapture(config)

# Capture full state
state = capture.capture_full_state()

# Returns:
# {
#   'timestamp': '2026-01-30T10:15:30',
#   'platform': 'windows',
#   'system_info': {...},
#   'services': {...},
#   'network': {...},
#   'files': {...},
#   'packages': {...},
#   'processes': [...],
#   'environment': {...},
#   'logs': {...}
# }
```

### StartupStateInitializer

```python
from src.core.state_capture import StartupStateInitializer

# Initialize
initializer = StartupStateInitializer(
    db=database,
    vector_store=vector_store,
    snapshot_engine=snapshot_engine
)

# Capture and initialize
summary = initializer.initialize()

# Returns:
# {
#   'initialized_at': '2026-01-30T10:15:30',
#   'elapsed_seconds': 12.5,
#   'snapshot_id': 'a1b2c3d4...',
#   'components_captured': {
#     'services': 12,
#     'ports': 5,
#     'files': 23,
#     'packages': 8,
#     'processes': 15
#   },
#   'system_info': {...}
# }
```

## Future Enhancements

- [ ] Automatic periodic baseline updates
- [ ] Differential snapshots (only changes)
- [ ] Baseline comparison tool
- [ ] Custom capture profiles
- [ ] Cloud storage integration
- [ ] Scheduled snapshots (cron-like)
