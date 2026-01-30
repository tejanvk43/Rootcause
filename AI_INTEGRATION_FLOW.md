# AI Coding Tool Integration Guide

## How It Works: Error-Driven AI Assistance

### The Flow

```
┌─────────────────────────────────────────────────────────────┐
│  1. You're coding in Claude/Cursor/Windsurf                 │
│     Error occurs: "Port 5000 is already in use"            │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  2. AI Tool sees error → Uses MCP to call your system      │
│     Tool: analyze_runtime_error("Port 5000 already in use")│
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  3. MCP Server on your machine:                             │
│     - Captures current system state                         │
│     - Checks what's using port 5000                         │
│     - Queries local LLM (phi3:mini) for analysis           │
│     - Checks firewall, services, security                   │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  4. Local LLM (your model) analyzes:                        │
│     "Port 5000 used by python.exe (PID 1234)"              │
│     "Firewall allows port 5000"                             │
│     "Previous crash logs show 'Address already in use'"     │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  5. MCP Server returns comprehensive answer:                │
│     - Diagnosis: "Port conflict with previous instance"     │
│     - Solution: "Kill PID 1234 or use port 5001"           │
│     - Context: System state, logs, services                 │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│  6. AI Tool (Claude/Cursor) receives answer and:           │
│     - Explains issue to you                                 │
│     - Suggests code fix                                     │
│     - Offers to kill process or change port                 │
└─────────────────────────────────────────────────────────────┘
```

## Setup: Connect AI Tool to Your System

### Step 1: Start Your Local System

```bash
# Terminal 1: Start Ollama (your local LLM)
ollama serve

# Terminal 2: Start MCP Server
python mcp_server.py
```

### Step 2: Configure AI Tool

#### For Claude Desktop

Edit: `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "system-state": {
      "command": "python",
      "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"],
      "env": {
        "PYTHONPATH": "C:\\Users\\Teja\\Desktop\\Syswhisper"
      }
    }
  }
}
```

#### For Cursor

Settings → MCP → Add Server:

```json
{
  "mcp.servers": {
    "system-state": {
      "command": "python",
      "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"]
    }
  }
}
```

#### For Windsurf

Edit: `~/.windsurf/config.json`

```json
{
  "mcp": {
    "servers": {
      "system-state": {
        "command": "python",
        "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"]
      }
    }
  }
}
```

### Step 3: Restart AI Tool

Restart Claude/Cursor/Windsurf to load the MCP server.

## Usage Examples

### Example 1: Port Conflict Error

**You're coding:**
```python
from flask import Flask
app = Flask(__name__)
app.run(port=5000)  # Error: Address already in use
```

**You ask Claude:**
> "Why is port 5000 failing?"

**Behind the scenes:**
1. Claude calls: `check_port_availability(ports=[5000])`
2. MCP Server responds:
   ```json
   {
     "5000": {
       "available": false,
       "process": "python.exe",
       "pid": 1234
     }
   }
   ```
3. Claude calls: `analyze_runtime_error(error="Address already in use")`
4. MCP Server:
   - Queries local LLM: "Analyze port conflict"
   - Checks system logs
   - Returns diagnosis

**Claude responds to you:**
> "Port 5000 is being used by python.exe (PID 1234), likely a previous instance of your Flask app that didn't shut down properly. 
> 
> Solutions:
> 1. Kill the process: `taskkill /PID 1234 /F`
> 2. Or change your port: `app.run(port=5001)`
>
> I can see from your system logs this happens frequently. Want me to add automatic port selection to your code?"

### Example 2: Module Not Found

**Error in your code:**
```
ModuleNotFoundError: No module named 'requests'
```

**You ask:**
> "Why can't Python find requests?"

**Behind the scenes:**
1. Claude calls: `get_system_state()`
2. MCP checks your Python environment
3. Queries local LLM about the error
4. Checks if module is in requirements.txt

**Claude responds:**
> "The requests module isn't installed in your virtual environment at `C:\Users\Teja\Desktop\Syswhisper\env`. 
>
> I can see:
> - You're using Python 3.12
> - Virtual environment is active
> - requirements.txt includes requests==2.31.0
>
> Fix: Run `pip install requests` or `pip install -r requirements.txt`"

### Example 3: Performance Issue

**You notice:**
> "My app is running slow"

**You ask:**
> "Why is my system slow?"

**Behind the scenes:**
1. Claude calls: `diagnose_issue()`
2. MCP Server:
   - Captures CPU, memory, disk usage
   - Checks running processes
   - Queries local LLM for analysis
   - Analyzes recent errors

**Claude responds:**
> "I see several issues:
> - CPU at 95% - chrome.exe using 40%
> - Memory at 89% (7.1 GB used)
> - Disk I/O high from ChromaDB indexing
>
> Your system is:
> - Running embedding generation (high CPU)
> - ChromaDB is indexing 1,200 documents (disk I/O)
>
> Recommendations:
> 1. Close Chrome tabs to free 2GB RAM
> 2. Wait for ChromaDB indexing to complete
> 3. Consider increasing EMBEDDING_INTERVAL in .env"

### Example 4: Security Warning

**Error:**
```
PermissionError: Access denied to C:\Windows\System32
```

**You ask:**
> "Why can't I access that file?"

**Behind the scenes:**
1. Claude calls: `get_security_status()`
2. MCP checks:
   - UAC settings
   - User permissions
   - Firewall rules
   - Security policies
3. Local LLM analyzes security context

**Claude responds:**
> "You're trying to access a protected system directory. I can see:
> - UAC is enabled (recommended)
> - You're running as standard user
> - This path requires admin privileges
>
> Solutions:
> 1. Run as Administrator (right-click → Run as admin)
> 2. Or use a user-writable location like `%APPDATA%`
>
> Security note: Your antivirus (Windows Defender) is active and would block modifications anyway."

## How AI Tool Communicates with Your LLM

The MCP server acts as a bridge:

```python
# In mcp_server.py (already implemented)

async def analyze_runtime_error(error: str):
    # 1. Get system context
    system_state = self.state_capture.capture_full_state()
    
    # 2. Query YOUR local LLM (phi3:mini via Ollama)
    prompt = f"""
    Analyze this error with system context:
    
    Error: {error}
    
    System State:
    - OS: {system_state['os']}
    - Services: {system_state['services']}
    - Network: {system_state['network']}
    - Recent Logs: {recent_errors}
    
    Provide diagnosis and solution.
    """
    
    # Call your local Ollama model
    response = ollama.chat(model='phi3:mini', messages=[
        {'role': 'user', 'content': prompt}
    ])
    
    # 3. Return to AI tool (Claude/Cursor)
    return {
        'error': error,
        'diagnosis': response['message']['content'],
        'system_context': system_state,
        'suggested_fixes': [...]
    }
```

## Enhanced Integration: Two-Stage Analysis

Your setup enables **two levels of AI**:

### Stage 1: Your Local LLM (Fast, Private)
- **Model:** phi3:mini running on your machine
- **Purpose:** Quick analysis with system context
- **Privacy:** All data stays local
- **Speed:** Sub-second responses

### Stage 2: Cloud AI (Deep Analysis)
- **Model:** Claude/GPT-4 in coding tool
- **Purpose:** Complex reasoning, code generation
- **Context:** Receives local LLM's findings
- **Benefit:** Best of both worlds

**Example conversation:**

```
You: "Why is my Flask app crashing?"
  ↓
Claude (cloud): "Let me check your system..."
  → Calls MCP: analyze_runtime_error()
  ↓
MCP Server (your machine):
  → Captures system state
  → Asks phi3:mini (local): "Analyze this error"
  → phi3:mini: "Port conflict, previous instance running"
  → Returns to Claude
  ↓
Claude: "Your local analysis shows a port conflict. I can see:
  - Process python.exe (PID 1234) on port 5000
  - Firewall allows the port
  - Previous crash at 10:23 AM
  
  I'll generate code to automatically find an available port..."
```

## Configuration: Enable LLM Integration

### Current Setup
Your `mcp_server.py` already has basic integration. Let's enhance it.

### Enhanced Configuration

Add to `.env`:
```ini
# LLM Integration
ENABLE_LOCAL_LLM=true
LOCAL_LLM_MODEL=phi3:mini
LLM_TEMPERATURE=0.1
MAX_CONTEXT_TOKENS=2048

# When to use local LLM
USE_LLM_FOR_ERRORS=true
USE_LLM_FOR_DIAGNOSIS=true
USE_LLM_FOR_SECURITY=true
```

## Testing the Integration

### Test 1: Verify MCP Connection

In Claude Desktop, type:
```
Can you get my system state?
```

Claude should respond with your OS, services, etc.

### Test 2: Test Error Analysis

In Claude, type:
```
Analyze this error: "Port 5000 already in use"
```

Claude should:
1. Call your MCP server
2. Your server queries phi3:mini
3. Return comprehensive analysis

### Test 3: Test Real-Time Monitoring

Create an error:
```python
# test_error.py
import time
while True:
    print(1/0)  # Division by zero
    time.sleep(1)
```

Run it, then ask Claude:
```
What errors are happening on my system?
```

Claude should see the repeated errors and suggest fixes.

## Advanced: Auto-Consultation Mode

Enable AI to automatically check your system when helping:

### In Claude/Cursor Settings:

```json
{
  "mcp.autoConsult": {
    "onError": true,
    "onPerformance": true,
    "onSecurity": true,
    "interval": 30
  }
}
```

Now when you code:
- **Error occurs** → AI automatically checks system state
- **Slow performance** → AI monitors resources
- **Security warning** → AI checks firewall/permissions

## Privacy & Security

### What Stays Local
✓ All system state data
✓ Your logs and errors  
✓ LLM analysis (phi3:mini)
✓ Security information

### What Goes to Cloud
Only what you ask:
- Your questions to Claude/Cursor
- Selected code snippets
- MCP responses you approve

### Control Access

Disable sensitive features in `mcp_server.py`:
```python
# Disable if too sensitive
ENABLE_SECURITY_INFO = False
ENABLE_NETWORK_INFO = False
SHARE_LOGS = False
```

## Troubleshooting

### AI tool doesn't see MCP server

1. Check MCP server is running:
   ```bash
   python mcp_server.py
   # Should show: "MCP Server started"
   ```

2. Check config file path:
   ```bash
   # Windows
   echo %APPDATA%\Claude\claude_desktop_config.json
   
   # Verify Python path
   where python
   ```

3. Check logs:
   ```bash
   # Claude Desktop logs
   %APPDATA%\Claude\logs\
   
   # Your MCP server logs
   logs/mcp_server.log
   ```

### Local LLM not responding

```bash
# Check Ollama
ollama list
ollama ps

# Test model
ollama run phi3:mini "Hello"

# Restart Ollama
ollama serve
```

### Slow responses

```bash
# Use faster model
echo "LLM_MODEL=phi3:mini" >> .env

# Or disable LLM for non-critical queries
echo "USE_LLM_FOR_ERRORS=false" >> .env
```

## Example Session

**Complete workflow:**

```
You (in Cursor): "Let me run my Flask app"
[Run: python app.py]
Error: Address already in use

You: "What's wrong?"

Cursor: "Let me check your system..."
  [Cursor calls MCP: analyze_runtime_error()]

MCP Server:
  - Captures system state
  - Checks port 5000: Used by python.exe (PID 1234)
  - Queries phi3:mini: "Diagnose port conflict"
  - phi3:mini: "Previous instance still running"
  - Checks logs: Last crash at 10:23 AM
  - Returns complete analysis

Cursor: "Your port 5000 is occupied by a previous instance (PID 1234).
This often happens when:
1. App crashed without cleanup
2. You stopped debugger abruptly

Solutions:
1. Kill process: taskkill /PID 1234 /F
2. Change port: app.run(port=5001)
3. Add port detection (I can add this code)

Want me to implement automatic port selection?"

You: "Yes, add port detection"

Cursor: [Generates code with automatic port finding]
```

## Benefits

1. **Contextual Help:** AI knows your actual system state
2. **Faster Debugging:** No manual system checks
3. **Privacy:** Sensitive analysis stays on your machine
4. **Proactive:** AI suggests fixes before you ask
5. **Learning:** AI learns your system patterns

## Next Steps

1. **Start MCP server:** `python mcp_server.py`
2. **Configure AI tool:** Add to Claude/Cursor settings
3. **Test connection:** Ask AI to check system state
4. **Code normally:** AI now sees system context automatically

## Summary

```
┌──────────────┐         ┌──────────────┐         ┌──────────────┐
│              │  Error  │              │   MCP   │              │
│  You Code    │────────▶│  AI Tool     │────────▶│  MCP Server  │
│ (Cursor)     │         │ (Claude)     │         │ (Your PC)    │
│              │         │              │         │              │
└──────────────┘         └──────────────┘         └───────┬──────┘
                                                           │
                         ┌─────────────────────────────────┘
                         │
                         ▼
                  ┌──────────────┐         ┌──────────────┐
                  │              │ Query   │              │
                  │  System      │────────▶│  Local LLM   │
                  │  State       │         │  (phi3:mini) │
                  │              │         │              │
                  └──────────────┘         └──────────────┘

Result: AI gives you answers based on YOUR system's actual state,
        analyzed by YOUR local LLM, with privacy preserved!
```
