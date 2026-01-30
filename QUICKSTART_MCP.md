# Quick Start: MCP Integration

## What is MCP?

Model Context Protocol (MCP) allows AI coding tools like Claude Desktop, Cursor, and Windsurf to access your system state in real-time while helping you code.

## Setup (5 minutes)

### 1. Install MCP SDK

```bash
pip install mcp
```

### 2. Test the Server

```bash
python mcp_server.py
```

You should see: "Starting System State MCP Server..."

Press Ctrl+C to stop.

### 3. Configure Your AI Tool

#### For Claude Desktop:

1. Open file: `%APPDATA%\Claude\claude_desktop_config.json`
2. Add:

```json
{
  "mcpServers": {
    "system-state": {
      "command": "python",
      "args": ["C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"]
    }
  }
}
```

3. Restart Claude Desktop

#### For Cursor:

1. Press Ctrl+Shift+P
2. Type "Preferences: Open Settings (JSON)"
3. Add:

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

4. Restart Cursor

#### For Windsurf:

1. Open `~/.windsurf/config.json`
2. Add MCP configuration
3. Restart Windsurf

## Try It Out

Open your AI tool and ask:

1. **"What's my system state?"**
   - AI will show services, memory, disk, network

2. **"Is port 5000 available?"**
   - AI will check if the port is free or in use

3. **"Why is my Node server failing to start?"**
   - AI will check ports, services, and analyze errors

4. **"Is MySQL running?"**
   - AI will check service status

5. **"What's using so much memory?"**
   - AI will show memory usage and top processes

## Example Conversation

**You:** I'm getting "port 3000 already in use" error

**AI (using MCP):** 
*[Calls check_port_availability({ports: [3000]})]

Port 3000 is being used by node.exe (PID 12345).

To fix this:
```bash
# Stop the process
taskkill /PID 12345 /F

# Or use a different port in your code
const PORT = 3001;
```

## Available Tools

The AI can now:

✅ Check system state (services, network, processes)
✅ Analyze runtime errors with system context
✅ Check port availability
✅ Verify service status
✅ Check package installation
✅ Diagnose system issues
✅ Get recent error logs
✅ Check security status
✅ Monitor system changes

## Benefits

- **Faster debugging**: AI sees your system state
- **Better suggestions**: AI knows what's installed
- **Proactive help**: AI warns about compatibility
- **Security insights**: AI can audit your setup

## Troubleshooting

### "MCP server not found"
- Check the file path in config is correct
- Make sure `mcp_server.py` exists

### "Permission denied"
- Run AI tool as Administrator (Windows)
- Or use `sudo` (Linux)

### "Server not responding"
- Check `logs/app.log` for errors
- Test server manually: `python mcp_server.py`

## Next Steps

See [MCP_INTEGRATION.md](MCP_INTEGRATION.md) for:
- Detailed configuration
- All available tools
- Advanced usage examples
- Custom configurations

---

**Ready!** Your AI coding tool can now access your system state in real-time.
