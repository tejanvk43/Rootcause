# Quick Start: System State Capture

## What's New

Your SystemStateRAG now captures a **complete baseline snapshot** of your system on startup! This provides:

- ✅ Complete service inventory
- ✅ Network port mappings
- ✅ Configuration file tracking
- ✅ Package versions
- ✅ System metrics
- ✅ Cross-platform (Windows & Linux)

## First Run

```bash
# Activate environment
.\env\Scripts\activate

# Run with baseline capture (first time)
python main.py
```

This will:
1. Capture your system's current state (~10-20 seconds)
2. Create a baseline snapshot in the database
3. Embed the state in the vector store for AI queries
4. Start normal monitoring

## Subsequent Runs

```bash
# Skip baseline capture if already done
python main.py --skip-init
```

## View Your Baseline

```bash
# Show system baseline summary
python cli.py show-baseline

# Show detailed info (including processes)
python cli.py show-baseline --verbose

# Export to JSON file
python cli.py export-baseline
```

## Example Output

```
============================================================
BASELINE SYSTEM STATE
============================================================
Captured: 2026-01-30T15:30:45
Snapshot: 7a8b9c0d1e2f...

------------------------------------------------------------
SYSTEM INFO:
------------------------------------------------------------
OS: Windows 10.0.20348
Hostname: YOUR-PC
CPU: 8 cores (16 logical)
Memory: 32.0 GB (available: 24.5 GB)
Disk: 500 GB (free: 250 GB)
Uptime: 2d 5h 12m

------------------------------------------------------------
SERVICES (12 total):
------------------------------------------------------------
✓ nginx                         running
✓ mysql                         running
✓ docker                        running
✗ apache2                       stopped
...

------------------------------------------------------------
NETWORK PORTS (5 listening):
------------------------------------------------------------
Port 80     -> nginx (PID: 1234)
Port 3306   -> mysqld (PID: 5678)
Port 5000   -> python.exe (PID: 9012)
...
```

## AI-Powered Queries

With the baseline captured, ask the AI:

- "What services were running at startup?"
- "Show me network ports in use"
- "Has the nginx config changed?"
- "What changed in the last hour?"
- "Which version of MySQL is installed?"

## Configuration

### Custom Monitored Paths

Edit `src/core/state_capture.py`:

```python
'monitor_paths': {
    'windows': [
        'C:\\nginx\\conf',
        'C:\\Apache24\\conf',
        'C:\\MyApp\\config'  # Add your paths
    ]
}
```

### Service Filters

Only capture specific services:

```python
'service_filters': [
    'nginx', 'apache', 'mysql', 'redis',
    'myapp'  # Add your service names
]
```

## CLI Commands

```bash
# View baseline
python cli.py show-baseline

# Show verbose details
python cli.py show-baseline -v

# Export to JSON
python cli.py export-baseline -o baseline.json

# Show database stats
python cli.py stats
```

## How It Works

1. **Capture**: On startup, scans your system comprehensively
   - OS info, hardware specs
   - Running services and their states
   - Listening ports and processes
   - Config files (with content hashes)
   - Installed packages
   - Environment variables

2. **Store**: Creates a snapshot in the database
   - Versioned for historical comparison
   - Retrievable by snapshot ID
   - Diff-able against future states

3. **Embed**: Indexes in vector store
   - Service states embedded for semantic search
   - Network bindings searchable
   - Config references available to AI

4. **Query**: AI uses baseline as context
   - "What changed?" comparisons
   - Root cause analysis
   - Configuration drift detection

## Performance

- **Capture time**: 5-30 seconds (depends on system size)
- **Storage**: ~1-5 MB per snapshot
- **Memory**: +50-100 MB during capture
- **No overhead** during normal operation

## Troubleshooting

### "Access Denied"
Some features require elevated privileges:

**Windows**: Run PowerShell as Administrator
```powershell
# Right-click PowerShell -> Run as Administrator
cd C:\Users\Teja\Desktop\Syswhisper
.\env\Scripts\activate
python main.py
```

**Linux**: Use sudo
```bash
sudo python main.py
```

### Slow Capture
Reduce scope in config:
```python
'capture_logs': False,      # Skip log capture
'capture_processes': False, # Skip process list
'log_lines': 50            # Fewer log entries
```

### Missing Services
Check that service names match filters in config:
```python
'service_filters': [
    'myservice'  # Add your service keyword
]
```

## Next Steps

1. **Run the app**: `python main.py`
2. **View baseline**: `python cli.py show-baseline`
3. **Ask questions**: Use the web UI to query your system state
4. **Monitor changes**: System continues monitoring as before

## Documentation

See [SYSTEM_STATE_CAPTURE.md](docs/SYSTEM_STATE_CAPTURE.md) for complete documentation.

---

**Need help?** The baseline capture is optional. Use `--skip-init` to disable it.
