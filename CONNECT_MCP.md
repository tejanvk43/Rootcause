# 🔌 Connect SystemStateVCS MCP Server

## Quick Start

### Step 1: Test the MCP Server

```bash
# Activate environment
env\Scripts\activate

# Test the server
python test_mcp.py
```

You should see output showing available tools.

### Step 2: Configure Your AI Assistant

#### For Claude Desktop ⭐ (Recommended)

1. **Find config file**:
   - Press `Win + R`
   - Type: `%APPDATA%\Claude`
   - Open `claude_desktop_config.json`

2. **Add this configuration**:
   ```json
   {
     "mcpServers": {
       "systemstate": {
         "command": "C:\\Users\\Teja\\Desktop\\Syswhisper\\env\\Scripts\\python.exe",
         "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\start_mcp_server.py"]
       }
     }
   }
   ```

3. **Restart Claude Desktop**

4. **Test it**: Ask Claude:
   - "What system changes happened recently?"
   - "Check if port 5000 is in use"
   - "Show me running services"

---

#### For Cline (VS Code)

1. Open VS Code Settings (`Ctrl + ,`)
2. Search for "MCP"
3. Edit `settings.json`:
   ```json
   {
     "cline.mcpServers": {
       "systemstate": {
         "command": "C:\\Users\\Teja\\Desktop\\Syswhisper\\env\\Scripts\\python.exe",
         "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\start_mcp_server.py"]
       }
     }
   }
   ```
4. Reload VS Code

---

#### For Cursor IDE

1. Open Command Palette (`Ctrl + Shift + P`)
2. Search "Preferences: Open User Settings (JSON)"
3. Add:
   ```json
   {
     "cursor.mcpServers": {
       "systemstate": {
         "command": "C:\\Users\\Teja\\Desktop\\Syswhisper\\env\\Scripts\\python.exe",
         "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\start_mcp_server.py"]
       }
     }
   }
   ```
4. Restart Cursor

---

## 🛠️ Available MCP Tools

| Tool | Description | Example |
|------|-------------|---------|
| `check_port` | Check if a port is in use | "Is port 5000 in use?" |
| `get_running_services` | List running services | "Show all services with 'sql' in name" |
| `get_recent_changes` | Get system changes | "What changed in the last hour?" |
| `get_snapshot_history` | View VCS history | "Show last 10 snapshots" |
| `get_snapshot_diff` | Compare snapshots | "Diff current vs last snapshot" |
| `query_monitoring_data` | Semantic search | "Find database connection errors" |

---

## 💬 Example Conversations

**You**: "Check if port 5000 is in use on my system"
**AI**: *Uses `check_port(5000)` tool* → "Yes, port 5000 is in use by Flask (process ID 12345)"

**You**: "What system changes happened in the last 2 hours?"
**AI**: *Uses `get_recent_changes(hours=2)` tool* → Lists recent service starts/stops, file changes, errors

**You**: "Show me all database-related errors"
**AI**: *Uses `query_monitoring_data(query="database error")` tool* → Returns semantic search results

---

## 🔍 Troubleshooting

### "MCP Server not found"
- Check the file paths in your config are correct
- Use **full absolute paths** with `\\` (double backslashes on Windows)

### "Python not found"
- Use the **virtual environment Python**: `env\Scripts\python.exe`
- Not the system Python

### "Connection timeout"
- Make sure `main.py` is running (for database access)
- The MCP server reads from the same database

### "No tools available"
- Restart your AI assistant after adding config
- Check `test_mcp.py` output for errors

---

## ✅ Verify Connection

In Claude/Cline/Cursor, type:

**"List all available MCP tools"**

You should see the 6 SystemStateVCS tools listed!

---

## 🎯 What This Enables

Your AI coding assistant can now:
- ✅ **See your live system state** (services, ports, processes)
- ✅ **Query recent changes** (last hour, day, week)
- ✅ **Search monitoring data** semantically
- ✅ **View version history** of system snapshots
- ✅ **Compare states** between snapshots
- ✅ **Troubleshoot issues** using real-time data

All **without leaving the chat**! 🚀
