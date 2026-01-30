# MCP Server Configuration for AI Coding Tools

## System State MCP Server

This MCP server provides system state, logs, and error analysis to AI coding tools like Claude Desktop, Cursor, Windsurf, and other MCP-compatible editors.

## Features

### Tools Available

1. **get_system_state** - Get current system state
   - Services, network, processes, security, environment
   - Optional log inclusion
   
2. **get_recent_errors** - Get recent error logs
   - System logs (Event Log on Windows, journalctl on Linux)
   - Database-tracked errors
   
3. **analyze_runtime_error** - Analyze errors with system context
   - Port conflicts
   - Permission issues
   - Missing dependencies
   - Service failures
   - Memory issues
   
4. **check_service_status** - Check specific services
   - Exact and fuzzy matching
   - Service details (PID, memory, status)
   
5. **check_port_availability** - Check if ports are free
   - Lists processes using ports
   - PIDs of blocking processes
   
6. **check_compatibility** - Check system compatibility
   - Package installation status
   - Architecture compatibility
   - Version compatibility
   
7. **diagnose_issue** - Comprehensive diagnosis
   - System health metrics
   - Resource usage
   - Security warnings
   - Recommendations
   
8. **get_system_changes** - Get recent changes
   - Historical system changes
   - Time-based queries
   
9. **get_security_status** - Get security state
   - Firewall status
   - Antivirus status
   - Open ports analysis
   - Security warnings

## Installation

### 1. Install MCP SDK

```bash
pip install mcp
```

### 2. Configure Your AI Coding Tool

#### Claude Desktop

Edit `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "system-state": {
      "command": "python",
      "args": [
        "C:\\Users\\Teja\\Desktop\\Syswhisper\\mcp_server.py"
      ],
      "env": {}
    }
  }
}
```

#### Cursor

Edit settings (Ctrl+Shift+P → "Preferences: Open Settings (JSON)"):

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

#### Windsurf (Codeium)

Edit `~/.windsurf/config.json`:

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

### 3. Restart Your AI Tool

Restart Claude Desktop, Cursor, or Windsurf to load the MCP server.

## Usage Examples

### Example 1: Debugging Port Conflicts

**User asks AI:**
> "My Node.js server won't start, says port 3000 is already in use"

**AI uses tool:**
```
check_port_availability({ports: [3000]})
```

**Result:**
```json
{
  "ports": {
    "3000": {
      "available": false,
      "status": "in_use",
      "process": "node.exe",
      "pid": 12345
    }
  }
}
```

**AI responds:**
> Port 3000 is being used by node.exe (PID 12345). You can stop it with:
> ```bash
> taskkill /PID 12345 /F
> ```

### Example 2: Analyzing Import Errors

**User asks AI:**
> "Getting ModuleNotFoundError: No module named 'flask'"

**AI uses tool:**
```
analyze_runtime_error({
  error_message: "ModuleNotFoundError: No module named 'flask'",
  language: "python"
})
```

**Result:**
```json
{
  "analysis": {
    "potential_causes": ["Missing dependency"],
    "recommendations": ["Install the missing package using pip"],
    "system_context": {
      "installed_packages": ["psutil", "requests", ...]
    }
  }
}
```

**AI responds:**
> Flask is not installed. Install it with:
> ```bash
> pip install flask
> ```

### Example 3: Service Not Running

**User asks AI:**
> "My Python app can't connect to MySQL"

**AI uses tools:**
```
check_service_status({service_names: ["mysql", "mariadb"]})
analyze_runtime_error({
  error_message: "Connection refused to localhost:3306",
  context: "Trying to connect to MySQL"
})
```

**AI responds:**
> MySQL service is not running. Start it with:
> - Windows: `net start MySQL80`
> - Linux: `sudo systemctl start mysql`

### Example 4: Memory Issues

**User asks AI:**
> "My process keeps crashing with MemoryError"

**AI uses tool:**
```
get_system_state({include_logs: false})
```

**Result shows:**
```json
{
  "state": {
    "system_info": {
      "memory_total_gb": 8.0,
      "memory_available_gb": 0.5,
      "memory_percent": 94
    }
  }
}
```

**AI responds:**
> Your system is using 94% of memory (only 0.5GB available out of 8GB). Options:
> 1. Close unnecessary applications
> 2. Optimize your code to use less memory
> 3. Process data in chunks instead of loading all at once

### Example 5: Security Analysis

**User asks AI:**
> "Is my development server secure?"

**AI uses tool:**
```
get_security_status()
```

**Result:**
```json
{
  "security": {
    "firewall": {"Domain": "enabled", "Private": "disabled"},
    "security_warnings": [
      "Privileged port 80 exposed publicly",
      "Privileged port 22 exposed publicly"
    ],
    "public_ports": [
      {"port": 80, "address": "0.0.0.0"},
      {"port": 22, "address": "0.0.0.0"}
    ]
  }
}
```

**AI responds:**
> ⚠️ Security concerns:
> - Port 80 and 22 are exposed to all interfaces (0.0.0.0)
> - Private network firewall is disabled
> 
> Recommendations:
> - Enable firewall on Private network
> - Bind services to localhost (127.0.0.1) for development
> - Use SSH key authentication for port 22

## Use Cases for AI Coding Tools

### 1. Runtime Error Diagnosis
When user encounters errors, AI can:
- Analyze error messages with system context
- Check if required services are running
- Verify ports are available
- Check for missing dependencies

### 2. Compatibility Checking
Before suggesting code changes, AI can:
- Check OS compatibility
- Verify package installation
- Check Python/Node/etc. versions
- Warn about architecture issues (ARM vs x86)

### 3. Performance Issues
AI can diagnose:
- High memory usage
- Disk space issues
- CPU bottlenecks
- Resource-intensive processes

### 4. Security Audits
AI can check:
- Firewall status
- Antivirus status
- Exposed ports
- User accounts
- Security policies

### 5. System Configuration
AI can verify:
- Environment variables
- Service configurations
- Network settings
- File permissions

## Testing the MCP Server

### Test Standalone

```bash
# Run the server
python mcp_server.py

# In another terminal, test with MCP inspector
npx @modelcontextprotocol/inspector python mcp_server.py
```

### Test in AI Tool

1. Open Claude Desktop/Cursor/Windsurf
2. Start a chat
3. Ask: "What's my system state?"
4. The AI should use the `get_system_state` tool

## Troubleshooting

### MCP Server Not Appearing

1. Check configuration file path
2. Verify Python path is correct
3. Check server logs: `logs/app.log`

### Permission Errors

Some operations require elevated privileges:
- **Windows**: Run AI tool as Administrator
- **Linux**: Use sudo or adjust permissions

### Tool Timeouts

For large state captures:
- Set `include_logs: false`
- Use specific tools instead of full state
- Increase timeout in AI tool settings

## Advanced Configuration

### Custom Filters

Edit `mcp_server.py` to customize:

```python
# Only capture specific services
self.state_capture = SystemStateCapture({
    'service_filters': ['nginx', 'mysql', 'redis'],
    'capture_logs': True,
    'log_lines': 50
})
```

### Performance Tuning

```python
# Disable expensive operations
async def _get_system_state(self, args: Dict) -> Dict:
    state = self.state_capture.capture_full_state()
    
    # Remove large data
    state.pop('files', None)  # Skip file scanning
    state.pop('logs', None)   # Skip log capture
    
    return {"status": "success", "state": state}
```

## Integration Benefits

✅ **Context-Aware Assistance**
- AI knows your system state when helping with errors

✅ **Faster Debugging**
- AI can diagnose issues without asking for system info

✅ **Proactive Warnings**
- AI can warn about compatibility issues before they occur

✅ **Security Insights**
- AI can audit security while coding

✅ **Resource Management**
- AI can suggest optimizations based on resource usage

## Future Enhancements

- [ ] Real-time monitoring (WebSocket support)
- [ ] Historical trend analysis
- [ ] Performance profiling integration
- [ ] Container/Docker support
- [ ] Cloud resource monitoring
- [ ] Custom alert triggers
- [ ] Automated remediation suggestions

## Support

For issues or questions:
1. Check logs: `logs/app.log`
2. Enable debug logging in `mcp_server.py`
3. Test tools individually with MCP inspector
4. Verify database is accessible

## License

Same as SystemStateRAG project.
