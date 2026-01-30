# Testing the Complete Integration

## The Setup: Two-Stage AI System

```
┌────────────────────────────────────────────────────────────┐
│                    YOUR DEVELOPMENT FLOW                    │
└────────────────────────────────────────────────────────────┘

You write code → Error occurs → Ask AI → Get answer with system context

┌──────────────┐         ┌──────────────┐         ┌──────────────┐
│   You Code   │  Error  │   AI Tool    │   MCP   │  MCP Server  │
│  (Cursor/    │────────▶│  (Claude/    │◀───────▶│ (Your PC)    │
│   Windsurf)  │         │   GPT-4)     │         │              │
└──────────────┘         └──────────────┘         └──────┬───────┘
                                                          │
                                                          ▼
                                                   ┌──────────────┐
                                                   │  Local LLM   │
                                                   │  (phi3:mini) │
                                                   │              │
                                                   │ • Analyzes   │
                                                   │ • Private    │
                                                   │ • Fast       │
                                                   └──────────────┘
```

## Step-by-Step Test

### Test 1: Start Everything

**Terminal 1 - Start Ollama:**
```powershell
ollama serve
```

Expected output:
```
Ollama is running on http://localhost:11434
```

**Terminal 2 - Start MCP Server:**
```powershell
cd C:\Users\Teja\Desktop\Syswhisper
.\env\Scripts\activate
python mcp_server.py
```

Expected output:
```
2026-01-31 10:00:00 - System State MCP Server initialized (LLM: True)
2026-01-31 10:00:00 - Starting System State MCP Server...
```

### Test 2: Configure Claude Desktop

**File:** `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "system-state": {
      "command": "C:\\Users\\Teja\\Desktop\\Syswhisper\\env\\Scripts\\python.exe",
      "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"],
      "env": {
        "PYTHONPATH": "C:\\Users\\Teja\\Desktop\\Syswhisper"
      }
    }
  }
}
```

**Restart Claude Desktop**

### Test 3: Verify Connection

In Claude Desktop, type:
```
Can you get my system state?
```

**Expected Response:**
Claude should respond with details about your system like:
- OS: Windows 11
- CPU usage: X%
- Memory: X GB available
- Services running
- Network ports

**Behind the scenes:**
1. Claude calls MCP: `get_system_state()`
2. Your MCP server captures state
3. Returns to Claude
4. Claude presents it to you

### Test 4: Test Error Analysis (The Key Feature!)

**Create a test error:**

Create `C:\Users\Teja\Desktop\Syswhisper\test_port_error.py`:
```python
from flask import Flask

app = Flask(__name__)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
```

**Run it twice:**
```powershell
# Terminal 1
python test_port_error.py

# Terminal 2 (will fail)
python test_port_error.py
```

**Error you'll see:**
```
OSError: [WinError 10048] Only one usage of each socket address 
(protocol/network address/port) is normally permitted
```

**Now ask Claude:**
```
I'm getting "OSError: [WinError 10048] Only one usage of each socket address"
What's wrong?
```

**Expected Response from Claude:**

> "Let me check your system..."
> 
> [Claude calls: `analyze_runtime_error(error_message="OSError: [WinError 10048]...")` ]
>
> "I can see the issue! Port 5000 is already in use by python.exe (PID: 12345).
> 
> **Analysis from your local system:**
> - Your MCP server analyzed this using phi3:mini
> - Port 5000: In use by python.exe
> - Firewall: Allows port 5000
> - Previous instance: Still running from 10:23 AM
>
> **Root Cause:**
> You started Flask but didn't stop the previous instance. The first python.exe 
> is still holding the port.
>
> **Fix (choose one):**
> 1. Kill the process:
>    ```powershell
>    taskkill /PID 12345 /F
>    ```
> 
> 2. Or use a different port:
>    ```python
>    app.run(host='0.0.0.0', port=5001)
>    ```
>
> 3. Or add automatic port detection (I can help with code)
>
> **Prevention:**
> Add this to your code:
> ```python
> if __name__ == '__main__':
>     import socket
>     sock = socket.socket()
>     sock.bind(('', 0))  # Find available port
>     port = sock.getsockname()[1]
>     sock.close()
>     app.run(port=port)
> ```
>
> Would you like me to implement the auto-port detection?"

**What just happened?**

1. **You asked Claude** about the error
2. **Claude called your MCP server** via `analyze_runtime_error()`
3. **Your MCP server:**
   - Captured system state (ports, processes, services)
   - Checked which process uses port 5000
   - Built context about the error
   - **Called your local LLM** (phi3:mini) with:
     - The error message
     - System context (OS, memory, services)
     - Port status
     - Recent logs
   - **phi3:mini analyzed** everything locally (private!)
   - Combined rule-based + LLM analysis
4. **MCP returned comprehensive answer** to Claude
5. **Claude presented** everything to you in friendly format

### Test 5: Test Module Error

**Ask Claude:**
```
I'm getting "ModuleNotFoundError: No module named 'pandas'"
```

**Expected Flow:**

1. Claude calls: `analyze_runtime_error(error_message="ModuleNotFoundError: pandas")`
2. Your MCP server:
   - Detects "module not found" pattern
   - Checks installed packages in your venv
   - Queries phi3:mini for analysis
   - Checks requirements.txt
3. Claude responds:
   ```
   The pandas module isn't installed. I can see:
   - You're in virtual environment at C:\Users\Teja\Desktop\Syswhisper\env
   - Python 3.12.x
   - Currently installed: 24 packages
   - pandas is NOT in your requirements.txt
   
   Fix: pip install pandas
   
   If you need it permanently: Add to requirements.txt
   ```

### Test 6: Test Security Warning

**Ask Claude:**
```
I'm getting "PermissionError: [WinError 5] Access is denied"
when trying to write to C:\Program Files
```

**Expected Response:**

Claude calls `get_security_status()` and `analyze_runtime_error()`, then responds:

```
This is a UAC (User Account Control) permission issue. I can see:

Security Status:
- UAC: Enabled (recommended)
- You're running as: Standard User
- Antivirus: Windows Defender Active
- Firewall: Enabled

Root Cause:
C:\Program Files is a protected directory. Your standard user 
account cannot write here without elevation.

Solutions (ranked by security):
1. Best: Use user directory instead
   - %APPDATA% or %LOCALAPPDATA%
   - Example: C:\Users\Teja\AppData\Local\YourApp

2. Alternative: Run as Administrator
   - Right-click → Run as Administrator
   - Security risk: Only for trusted apps

3. Development: Use virtual environment
   - Your current venv: C:\Users\Teja\Desktop\Syswhisper\env
   - Already isolated and writable

Want me to update your code to use user directories?
```

### Test 7: Test Performance Issue

**Ask Claude:**
```
My app is running very slow. Can you check my system?
```

**Expected Response:**

Claude calls `diagnose_issue()`, your local LLM analyzes, returns:

```
I've analyzed your system. Here's what I found:

Current Status:
- CPU: 85% (high)
  - chrome.exe: 35%
  - python.exe: 40%
  - ChromaDB indexing: High CPU

- Memory: 7.1 GB / 8 GB (89% used)
  - chrome.exe: 2.1 GB
  - python.exe: 1.8 GB
  - Available: 0.9 GB

- Disk I/O: High
  - ChromaDB: Writing to data/chromadb/
  - 1,245 documents being indexed

Root Cause:
Your app is embedding and indexing documents, which is CPU-intensive.
Combined with Chrome using significant memory, system is under pressure.

Immediate Fixes:
1. Close Chrome tabs: Free ~1.5 GB RAM
2. Wait for indexing to complete (check logs/app.log)
3. Increase EMBEDDING_INTERVAL in .env (currently 60 seconds)

Long-term:
1. Add more RAM (8GB → 16GB recommended)
2. Use batch processing for embeddings
3. Schedule heavy tasks during off-hours

Want me to adjust your embedding configuration?
```

## Verification Checklist

After each test, verify:

- [ ] **Claude receives system state** - Check Claude shows actual system info
- [ ] **MCP server logs activity** - Check Terminal 2 shows requests
- [ ] **Local LLM is queried** - See "Querying local LLM (phi3:mini)..." in logs
- [ ] **Analysis includes system context** - Claude mentions specific processes/ports
- [ ] **Solutions are specific** - Not generic advice, but actual PIDs/paths
- [ ] **Privacy preserved** - All analysis happens locally first

## Debug Issues

### Claude doesn't see MCP server

**Check config file:**
```powershell
notepad %APPDATA%\Claude\claude_desktop_config.json
```

**Check paths:**
```powershell
# Verify Python path
C:\Users\Teja\Desktop\Syswhisper\env\Scripts\python.exe --version

# Verify MCP server exists
dir C:\Users\Teja\Desktop\Syswhisper\mcp_server.py
```

**Check Claude logs:**
```powershell
dir %APPDATA%\Claude\logs\
```

### MCP server crashes

**Check dependencies:**
```powershell
.\env\Scripts\activate
pip list | findstr "mcp ollama"
```

**Test manually:**
```powershell
python mcp_server.py
# Should start without errors
```

**Check Ollama:**
```powershell
ollama list
ollama ps
```

### Local LLM not responding

**Test Ollama directly:**
```powershell
ollama run phi3:mini "Test message"
```

**Check .env:**
```powershell
type .env | findstr "LLM"
```

Should show:
```
ENABLE_LOCAL_LLM=true
LLM_MODEL=phi3:mini
```

### Slow responses

**Monitor LLM:**
```powershell
# Watch Ollama
ollama ps
```

**Reduce LLM usage for non-critical queries:**

Edit `.env`:
```ini
ENABLE_LOCAL_LLM=true
LLM_MODEL=phi3:mini  # Fast model
LLM_TEMPERATURE=0.1  # More focused
```

## Success Criteria

You'll know it's working when:

1. **Claude mentions your system specifically:**
   - "I can see port 5000 is used by python.exe (PID 1234)"
   - Not generic: "Port might be in use"

2. **Responses include LLM analysis:**
   - Claude says "According to analysis of your system..."
   - References specific services, processes, files

3. **Solutions are actionable:**
   - Exact commands with actual PIDs
   - Real paths from your system
   - Specific to your configuration

4. **Fast responses:**
   - Local LLM: < 5 seconds
   - Full analysis: < 10 seconds

5. **Privacy maintained:**
   - Check MCP logs: No external calls
   - All analysis via localhost:11434 (Ollama)
   - Data doesn't leave your machine

## Next: Use It While Coding

Now that it works, use it naturally:

- **Hit an error?** Just ask Claude
- **App slow?** Ask Claude to check
- **Permission denied?** Claude will check security
- **Module missing?** Claude will check venv

Claude now has **full context** of your system and can give **specific** solutions instead of generic advice!

## Example Real Development Session

```
You: [Writing Flask app]
     [Run: python app.py]
     Error: Port in use

You: "Why is my Flask app failing?"

Claude: "Port 5000 is taken by python.exe (PID 8432).
         Kill it or use port 5001."

You: "Kill it"

Claude: [Executes] taskkill /PID 8432 /F
        "Done. Try running again."

You: [Run: python app.py]
     [Works!]

You: "App seems slow"

Claude: "CPU at 92%. ChromaDB is indexing.
         Want to pause indexing while developing?"

You: "Yes"

Claude: [Updates config]
        "Set EMBEDDING_INTERVAL=300.
         Will index every 5 min instead of 1 min."

You: [Coding continues smoothly]
```

This is the **future of coding** - AI that knows your system!
