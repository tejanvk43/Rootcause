# SystemStateVCS MCP Server Configuration

## For Claude Desktop

Add this to your Claude Desktop config file:

**Windows**: `%APPDATA%\Claude\claude_desktop_config.json`
**Mac**: `~/Library/Application Support/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "systemstate": {
      "command": "python",
      "args": [
        "C:\\Users\\Teja\\Desktop\\Syswhisper\\start_mcp_server.py"
      ],
      "env": {
        "PYTHONPATH": "C:\\Users\\Teja\\Desktop\\Syswhisper"
      }
    }
  }
}
```

## For Cline (VS Code Extension)

Add to VS Code settings (`.vscode/settings.json` or User Settings):

```json
{
  "cline.mcpServers": {
    "systemstate": {
      "command": "python",
      "args": [
        "C:\\Users\\Teja\\Desktop\\Syswhisper\\start_mcp_server.py"
      ],
      "env": {
        "PYTHONPATH": "C:\\Users\\Teja\\Desktop\\Syswhisper"
      }
    }
  }
}
```

## For Cursor IDE

Add to Cursor settings (`.cursor/config.json`):

```json
{
  "mcpServers": {
    "systemstate": {
      "command": "python",
      "args": [
        "C:\\Users\\Teja\\Desktop\\Syswhisper\\start_mcp_server.py"
      ],
      "env": {
        "PYTHONPATH": "C:\\Users\\Teja\\Desktop\\Syswhisper"
      }
    }
  }
}
```

## Available MCP Tools

Once connected, the AI assistant can use these tools:

### 1. `check_port(port, protocol="tcp")`
Check if a network port is in use and what process is using it.

**Example**: "Is port 5000 in use?"

### 2. `get_running_services(filter?, limit=50)`
Get list of currently running services/processes.

**Example**: "Show me all running services with 'sql' in the name"

### 3. `get_recent_changes(component?, hours=24, limit=100)`
Get recent system state changes.

**Example**: "What changes happened to nginx in the last 6 hours?"

### 4. `get_snapshot_history(limit=50)`
Get version control history of system snapshots.

**Example**: "Show me the last 10 system snapshots"

### 5. `get_snapshot_diff(from_ref, to_ref?)`
Compare two system snapshots.

**Example**: "What changed between snapshot abc123 and the current state?"

### 6. `query_monitoring_data(query, limit=10)`
Semantic search across monitoring data.

**Example**: "Find all errors related to database connections"

## Testing the MCP Server

Test if the server works:

```bash
# Activate your environment first
env\Scripts\activate

# Test the MCP server
python start_mcp_server.py
```

You should see: "MCP Server initialized. Listening on stdio..."

Press Ctrl+C to stop.

## Restart Your AI Assistant

After adding the configuration:

1. **Claude Desktop**: Restart the app
2. **Cline**: Reload VS Code window (Ctrl+Shift+P → "Reload Window")
3. **Cursor**: Restart Cursor

## Using in Chat

Once connected, you can ask questions like:

- "Check if port 5000 is in use"
- "Show me all running services"
- "What system changes happened in the last hour?"
- "Compare the current state to the last snapshot"
- "Find all database-related errors"

The AI will automatically use the MCP tools to fetch real-time data from your system!
