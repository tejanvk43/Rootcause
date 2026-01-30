# Testing Guide - System State Capture

## Quick Test

Run these commands to test the new baseline capture feature:

### 1. First Run (Capture Baseline)

```powershell
# Activate environment
.\env\Scripts\activate

# Run with baseline capture
python main.py
```

**Expected Output:**
```
============================================================
INITIALIZING SYSTEM STATE
============================================================
Step 1/3: Capturing complete system state...
Step 2/3: Creating initial snapshot...
Step 3/3: Embedding in vector database...
============================================================
INITIALIZATION COMPLETE (10-20s)
Snapshot: 7a8b9c0d...
Services: 10-20
Ports: 3-10
Files: 5-50
============================================================

============================================================
SYSTEM STATE BASELINE CAPTURED
============================================================
Snapshot ID: 7a8b9c0d...
Services captured: 10-20
Network ports: 3-10
Config files: 5-50
Packages: 5-20
Time taken: 10.00-20.00s
============================================================
```

### 2. View Baseline

```powershell
# Open new PowerShell, activate environment
.\env\Scripts\activate

# View captured baseline
python cli.py show-baseline
```

**Expected Output:**
```
============================================================
BASELINE SYSTEM STATE
============================================================
Captured: 2026-01-30T15:30:45...
Snapshot: 7a8b9c0d...

------------------------------------------------------------
SYSTEM INFO:
------------------------------------------------------------
OS: Windows 10.0.20348
Hostname: YOUR-PC
CPU: 8 cores (16 logical)
Memory: XX.X GB (available: XX.X GB)
Disk: XXX GB (free: XXX GB)
Uptime: Xd Xh Xm

------------------------------------------------------------
SERVICES (X total):
------------------------------------------------------------
✓ service1                      running
✓ service2                      running
...

------------------------------------------------------------
NETWORK PORTS (X listening):
------------------------------------------------------------
Port 5000  -> python.exe (PID: XXXX)
Port 80    -> nginx (PID: XXXX)
...
```

### 3. Export Baseline

```powershell
python cli.py export-baseline
```

**Expected:**
- Creates `baseline_YYYYMMDD_HHMMSS.json` file
- File size 100-500 KB (depends on system)

### 4. Verify Database Stats

```powershell
python cli.py stats
```

**Expected Output:**
```
============================================================
DATABASE STATISTICS
============================================================
Total changes: XX
Indexed changes: XX
Unindexed changes: XX
============================================================
```

### 5. Skip Init on Second Run

```powershell
# Should be much faster
python main.py --skip-init
```

**Expected:**
- No baseline capture
- Faster startup (3-5 seconds)
- Message: "Skipping initial state capture (--skip-init)"

## Detailed Test Cases

### Test Case 1: Platform Detection

**Goal:** Verify cross-platform support

**Windows:**
```powershell
python -c "from src.core.state_capture import SystemStateCapture; c = SystemStateCapture(); print(c.platform)"
```
**Expected:** `windows`

**Linux:**
```bash
python -c "from src.core.state_capture import SystemStateCapture; c = SystemStateCapture(); print(c.platform)"
```
**Expected:** `linux`

### Test Case 2: Service Capture

**Windows:**
```powershell
python -c "from src.core.state_capture import SystemStateCapture; import json; c = SystemStateCapture(); s = c._capture_services(); print(json.dumps(s, indent=2))"
```

**Expected:** JSON with Windows services

**Linux:**
```bash
sudo python -c "from src.core.state_capture import SystemStateCapture; import json; c = SystemStateCapture(); s = c._capture_services(); print(json.dumps(s, indent=2))"
```

**Expected:** JSON with systemd services

### Test Case 3: Network State

```powershell
python -c "from src.core.state_capture import SystemStateCapture; import json; c = SystemStateCapture(); n = c._capture_network(); print('Ports:', len(n['listening_ports']))"
```

**Expected:** Number of listening ports (usually 5-20)

### Test Case 4: System Info

```powershell
python -c "from src.core.state_capture import SystemStateCapture; import json; c = SystemStateCapture(); i = c._capture_system_info(); print(json.dumps(i, indent=2))"
```

**Expected:** JSON with OS, CPU, memory, disk info

### Test Case 5: Full State Capture

```powershell
python -c "from src.core.state_capture import SystemStateCapture; c = SystemStateCapture(); s = c.capture_full_state(); print('Components:', list(s.keys()))"
```

**Expected:**
```
Components: ['timestamp', 'platform', 'system_info', 'services', 'network', 'files', 'packages', 'processes', 'environment', 'logs']
```

### Test Case 6: Snapshot Creation

```powershell
# Run main.py and check logs
python main.py 2>&1 | Select-String "Snapshot"
```

**Expected:** Lines with snapshot IDs

### Test Case 7: Vector Store Embedding

```powershell
# After running main.py, check vector store
python -c "from src.storage.vector_store import LocalVectorStore; from pathlib import Path; vs = LocalVectorStore(Path('./data/chromadb'), None); print('Total docs:', vs.get_count())"
```

**Expected:** Increased document count after baseline capture

## Error Testing

### Test Case 8: Access Denied (Non-Admin)

```powershell
# Run as normal user
python main.py
```

**Expected:**
- Warnings about access denied
- Continues with partial data
- Still creates baseline

### Test Case 9: Missing Tools

**Windows (without PowerShell - unlikely):**
- Should fall back to pywin32
- Or skip services with warning

**Linux (without systemctl):**
- Should skip services with warning
- Continue with other components

### Test Case 10: Large Config Directories

**Create large test directory:**
```powershell
mkdir C:\test_large_config
for ($i=1; $i -le 100; $i++) { echo "test" > "C:\test_large_config\file$i.txt" }
```

**Update config in state_capture.py:**
```python
'monitor_paths': {
    'windows': ['C:\\test_large_config']
}
```

**Expected:**
- Should scan all files
- May take longer
- Files >10MB skipped

## Performance Testing

### Test Case 11: Capture Time

```powershell
Measure-Command { python main.py }
```

**Expected:**
- Light systems: 10-20 seconds
- Heavy systems: 20-40 seconds

### Test Case 12: Memory Usage

**Before:**
```powershell
$before = (Get-Process python).WorkingSet64 / 1MB
```

**During capture:** Run `python main.py` in another window

**After:**
```powershell
$after = (Get-Process python).WorkingSet64 / 1MB
Write-Host "Memory increase: $($after - $before) MB"
```

**Expected:** +50-150 MB during capture

## Integration Testing

### Test Case 13: Web UI Query

1. Start application: `python main.py`
2. Open browser: http://localhost:5000
3. Ask: "What services are running?"
4. **Expected:** AI references baseline state

### Test Case 14: History Toggle

1. Open web UI
2. Turn OFF "Use History"
3. Ask: "What is the system uptime?"
4. **Expected:** Response based on current state only

### Test Case 15: View State Button

1. Open web UI
2. Click "View State" button
3. **Expected:** Modal with current system JSON

## Regression Testing

### Test Case 16: Existing Functionality

After implementing baseline capture, verify:

- [x] File monitoring still works
- [x] Vector store queries still work
- [x] LLM reasoning still works
- [x] Web UI still loads
- [x] Database still stores changes

### Test Case 17: Demo Data Loading

```powershell
# Should not interfere with baseline
python main.py
# Check that demo data was not loaded
```

**Expected:** No demo data messages

## Troubleshooting

### Problem: "Access Denied" on Network Ports

**Solution:** Run as Administrator
```powershell
# Right-click PowerShell -> Run as Administrator
python main.py
```

### Problem: Slow Capture (>60 seconds)

**Solution:** Disable logs or reduce scope
```python
# Edit src/core/state_capture.py
'capture_logs': False,
'log_lines': 50
```

### Problem: "No baseline state found"

**Solution:** Run main.py first
```powershell
python main.py  # Captures baseline
python cli.py show-baseline  # Then view it
```

### Problem: Services Not Captured

**Solution:** Check service filters
```python
# Edit src/core/state_capture.py
'service_filters': [
    'nginx', 'apache', 'mysql',
    'myservice'  # Add your service
]
```

## Success Criteria

All tests pass if:

✅ **Baseline Capture**
- Runs without critical errors
- Creates snapshot in database
- Embeds in vector store
- Takes <60 seconds

✅ **CLI Tools**
- `show-baseline` displays system info
- `export-baseline` creates valid JSON
- `stats` shows database numbers

✅ **Integration**
- Existing functionality works
- AI can query baseline
- Web UI functional

✅ **Error Handling**
- Works without admin (with warnings)
- Handles missing tools gracefully
- Continues on errors

## Automated Test Script

```powershell
# test_baseline.ps1

Write-Host "Testing System State Capture..." -ForegroundColor Cyan

# Test 1: Capture baseline
Write-Host "`n[1/5] Capturing baseline..." -ForegroundColor Yellow
python main.py --skip-init 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ Main.py runs" -ForegroundColor Green
} else {
    Write-Host "✗ Main.py failed" -ForegroundColor Red
}

# Test 2: Show baseline
Write-Host "`n[2/5] Viewing baseline..." -ForegroundColor Yellow
$output = python cli.py show-baseline
if ($output -match "BASELINE SYSTEM STATE") {
    Write-Host "✓ Baseline viewable" -ForegroundColor Green
} else {
    Write-Host "✗ Baseline not found" -ForegroundColor Red
}

# Test 3: Export baseline
Write-Host "`n[3/5] Exporting baseline..." -ForegroundColor Yellow
python cli.py export-baseline -o test_baseline.json
if (Test-Path "test_baseline.json") {
    Write-Host "✓ Export successful" -ForegroundColor Green
    Remove-Item "test_baseline.json"
} else {
    Write-Host "✗ Export failed" -ForegroundColor Red
}

# Test 4: Stats
Write-Host "`n[4/5] Checking database stats..." -ForegroundColor Yellow
$output = python cli.py stats
if ($output -match "DATABASE STATISTICS") {
    Write-Host "✓ Stats available" -ForegroundColor Green
} else {
    Write-Host "✗ Stats failed" -ForegroundColor Red
}

# Test 5: Skip init
Write-Host "`n[5/5] Testing --skip-init..." -ForegroundColor Yellow
$output = python main.py --skip-init 2>&1
if ($output -match "Skipping") {
    Write-Host "✓ Skip init works" -ForegroundColor Green
} else {
    Write-Host "✗ Skip init failed" -ForegroundColor Red
}

Write-Host "`nAll tests complete!" -ForegroundColor Cyan
```

Run with:
```powershell
.\test_baseline.ps1
```
