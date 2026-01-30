# Quick Start: AI Tool Integration

## 🚀 5-Minute Setup

### 1. Start Your Services

```powershell
# Terminal 1: Start Ollama (your local AI)
ollama serve

# Terminal 2: Start MCP Server (connects AI tools to your system)
cd C:\Users\Teja\Desktop\Syswhisper
.\env\Scripts\activate
python mcp_server.py
```

### 2. Configure Your AI Tool

#### Claude Desktop
Edit: `%APPDATA%\Claude\claude_desktop_config.json`
```json
{
  "mcpServers": {
    "system-state": {
      "command": "C:\\Users\\Teja\\Desktop\\Syswhisper\\env\\Scripts\\python.exe",
      "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"]
    }
  }
}
```

#### Cursor
Settings → Extensions → MCP Servers → Add:
```json
{
  "system-state": {
    "command": "python",
    "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"]
  }
}
```

### 3. Restart AI Tool

Restart Claude Desktop or Cursor to load the connection.

### 4. Test It!

In Claude/Cursor, type:
```
Can you check my system state?
```

Should respond with your actual OS, CPU, memory, services!

## ✨ What You Can Now Do

### Ask About Errors
```
You: "Getting 'Port 5000 already in use' error"

AI: "Port 5000 is used by python.exe (PID 1234).
     Kill it: taskkill /PID 1234 /F"
```

### Check System Health
```
You: "Why is my app slow?"

AI: "CPU at 95%, ChromaDB is indexing.
     Chrome using 2GB RAM. Close tabs or wait for indexing."
```

### Debug Security Issues
```
You: "Permission denied error"

AI: "UAC is enabled. You're a standard user.
     Run as admin or use %APPDATA% instead of C:\Program Files"
```

### Check Services
```
You: "Is my database running?"

AI: "Checking... Yes, MSSQLSERVER is running (PID 4532).
     Started at 09:15 AM."
```

## 🔥 How It Works

```
You ask question → Claude/Cursor → MCP Server (your PC) → 
→ Captures system state → Queries local LLM (phi3:mini) → 
→ Returns answer → Claude formats it → You get specific solution!
```

**Privacy:** All analysis happens on YOUR machine. Nothing goes to cloud except your question and the final answer.

## 📋 Available Tools

Your AI tool can now:

1. **get_system_state** - Full system snapshot
2. **get_recent_errors** - Recent system errors
3. **analyze_runtime_error** - Smart error analysis with context
4. **check_service_status** - Check if services are running
5. **check_port_availability** - See what's using ports
6. **check_compatibility** - System requirements check
7. **diagnose_issue** - Comprehensive diagnosis
8. **get_system_changes** - Recent system changes
9. **get_security_status** - Firewall, antivirus, ports

## 🎯 Example Session

```
[You're coding Flask app]

You: python app.py
Error: Address already in use

You: "What's wrong?"

Claude (auto-checks your system):
  - Calls: analyze_runtime_error()
  - Finds: python.exe on port 5000 (PID 8432)
  - Queries local LLM for analysis
  - Checks firewall: Port allowed
  - Checks logs: Previous crash at 10:23 AM

Claude: "Port 5000 is occupied by a previous Python instance (PID 8432).
         
         This happened because:
         • Your app crashed at 10:23 AM
         • Process didn't clean up properly
         • Port is still held by zombie process
         
         Fix:
         1. Kill process: taskkill /PID 8432 /F
         2. Or use different port: app.run(port=5001)
         
         Want me to add auto-port detection to your code?"

You: "Yes, add it"

Claude: [Generates code with automatic port selection]

You: [Runs successfully!]
```

## 🔧 Configuration

Edit [.env](.env) to customize:

```ini
# Enable/disable local LLM analysis
ENABLE_LOCAL_LLM=true

# Which model to use
LLM_MODEL=phi3:mini

# Analysis creativity (0.0 = focused, 1.0 = creative)
LLM_TEMPERATURE=0.1
```

## 🐛 Troubleshooting

### AI tool doesn't see MCP server
```powershell
# Check MCP server is running
# Terminal should show: "System State MCP Server initialized (LLM: True)"

# Verify config file
notepad %APPDATA%\Claude\claude_desktop_config.json
```

### Local LLM not responding
```powershell
# Test Ollama
ollama list
ollama run phi3:mini "test"

# Check .env
type .env | findstr "LLM"
```

### Slow responses
```ini
# In .env, use faster model
LLM_MODEL=phi3:mini
```

## 📚 Documentation

- [AI_INTEGRATION_FLOW.md](AI_INTEGRATION_FLOW.md) - Detailed flow explanation
- [TEST_INTEGRATION.md](TEST_INTEGRATION.md) - Step-by-step testing guide
- [MCP_INTEGRATION.md](MCP_INTEGRATION.md) - Full MCP documentation
- [QUICKSTART_MCP.md](QUICKSTART_MCP.md) - Quick setup guide

## 💡 Tips

1. **Keep MCP server running** while coding
2. **Ask naturally** - "Why is X failing?" not "Run tool Y"
3. **AI auto-detects** which tools to use
4. **Privacy-first** - All analysis local
5. **Fast** - Local LLM responds in seconds

## 🎉 You're Ready!

Now when you code:
- Errors? AI checks your system automatically
- Slow? AI monitors resources
- Security issue? AI checks permissions
- Module missing? AI checks your venv

**Your AI coding assistant now has full system context!**

---

**Next:** Just code normally. When issues arise, ask your AI tool. It will automatically query your system and give specific solutions! 🚀
