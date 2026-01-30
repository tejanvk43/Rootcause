#!/usr/bin/env python3
"""
MCP Server for SystemStateVCS.

Exposes READ-ONLY tools for AI coding assistants (Cursor, Windsurf, etc.)
to query infrastructure state.

Tools:
    - check_port(port): Check if a port is in use and by what process
    - get_running_services(): Get list of running services
    - get_recent_changes(component?): Get recent system state changes

CRITICAL: MCP tools are READ-ONLY. They NEVER modify system state.
"""

import json
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

logger = logging.getLogger(__name__)


class MCPServer:
    """
    Model Context Protocol server for infrastructure state queries.
    
    Provides structured JSON responses suitable for LLM consumption.
    All operations are read-only and stateless.
    """
    
    def __init__(self, snapshot_engine=None, diff_engine=None, database=None):
        """
        Initialize MCP server.
        
        Args:
            snapshot_engine: Optional SnapshotEngine for VCS queries
            diff_engine: Optional DiffEngine for diff queries
            database: Optional Database for change log queries
        """
        self.snapshot_engine = snapshot_engine
        self.diff_engine = diff_engine
        self.database = database
        
        # Tool definitions for MCP protocol
        self.tools = {
            "check_port": {
                "description": "Check if a network port is in use and what process is using it",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "port": {
                            "type": "integer",
                            "description": "Port number to check (1-65535)"
                        },
                        "protocol": {
                            "type": "string",
                            "enum": ["tcp", "udp"],
                            "default": "tcp",
                            "description": "Protocol to check"
                        }
                    },
                    "required": ["port"]
                }
            },
            "get_running_services": {
                "description": "Get list of currently running services/processes with their status",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "filter": {
                            "type": "string",
                            "description": "Optional filter string to match service names"
                        },
                        "limit": {
                            "type": "integer",
                            "default": 50,
                            "description": "Maximum number of services to return"
                        }
                    }
                }
            },
            "get_recent_changes": {
                "description": "Get recent system state changes, optionally filtered by component",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "component": {
                            "type": "string",
                            "description": "Optional component name to filter (e.g., 'nginx', 'mysql')"
                        },
                        "hours": {
                            "type": "integer",
                            "default": 24,
                            "description": "Look back this many hours"
                        },
                        "limit": {
                            "type": "integer",
                            "default": 20,
                            "description": "Maximum changes to return"
                        }
                    }
                }
            },
            "get_snapshot_diff": {
                "description": "Get diff between two snapshots or current HEAD and its parent",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "snapshot_id": {
                            "type": "string",
                            "description": "Snapshot ID to diff (uses HEAD if not provided)"
                        }
                    }
                }
            },
            "get_system_state": {
                "description": "Get current system state summary including services and open ports",
                "parameters": {
                    "type": "object",
                    "properties": {}
                }
            }
        }
    
    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Get MCP tool definitions for registration."""
        return [
            {"name": name, **spec}
            for name, spec in self.tools.items()
        ]
    
    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """
        Call an MCP tool by name.
        
        Args:
            tool_name: Name of the tool to call
            arguments: Tool arguments
            
        Returns:
            Tool result as structured JSON
        """
        if tool_name not in self.tools:
            return {"error": f"Unknown tool: {tool_name}"}
        
        try:
            if tool_name == "check_port":
                return self.check_port(**arguments)
            elif tool_name == "get_running_services":
                return self.get_running_services(**arguments)
            elif tool_name == "get_recent_changes":
                return self.get_recent_changes(**arguments)
            elif tool_name == "get_snapshot_diff":
                return self.get_snapshot_diff(**arguments)
            elif tool_name == "get_system_state":
                return self.get_system_state(**arguments)
            else:
                return {"error": f"Tool not implemented: {tool_name}"}
        except Exception as e:
            logger.error(f"Tool {tool_name} failed: {e}")
            return {"error": str(e)}
    
    def check_port(self, port: int, protocol: str = "tcp") -> Dict[str, Any]:
        """
        Check if a port is in use.
        
        Returns:
            {
                "port": 80,
                "protocol": "tcp",
                "in_use": true,
                "process": "nginx",
                "pid": 1234,
                "address": "0.0.0.0"
            }
        """
        import psutil
        
        result = {
            "port": port,
            "protocol": protocol,
            "in_use": False,
            "process": None,
            "pid": None,
            "address": None
        }
        
        try:
            kind = 'tcp' if protocol == 'tcp' else 'udp'
            connections = psutil.net_connections(kind=kind)
            
            for conn in connections:
                if conn.laddr.port == port:
                    result["in_use"] = True
                    result["address"] = conn.laddr.ip
                    result["pid"] = conn.pid
                    
                    if conn.pid:
                        try:
                            proc = psutil.Process(conn.pid)
                            result["process"] = proc.name()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    break
                    
        except Exception as e:
            result["error"] = str(e)
        
        return result
    
    def get_running_services(
        self,
        filter: Optional[str] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """
        Get running services/processes.
        
        Returns:
            {
                "services": [
                    {"name": "nginx", "pid": 1234, "status": "running", "cpu_percent": 0.5},
                    ...
                ],
                "total": 150,
                "filtered": 50
            }
        """
        import psutil
        
        services = []
        total = 0
        
        try:
            for proc in psutil.process_iter(['pid', 'name', 'status', 'cpu_percent', 'memory_percent']):
                try:
                    info = proc.info
                    total += 1
                    
                    # Apply filter
                    if filter and filter.lower() not in info['name'].lower():
                        continue
                    
                    services.append({
                        "name": info['name'],
                        "pid": info['pid'],
                        "status": info['status'],
                        "cpu_percent": round(info['cpu_percent'] or 0, 2),
                        "memory_percent": round(info['memory_percent'] or 0, 2)
                    })
                    
                    if len(services) >= limit:
                        break
                        
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
                    
        except Exception as e:
            return {"error": str(e)}
        
        # Sort by CPU usage
        services.sort(key=lambda x: x['cpu_percent'], reverse=True)
        
        return {
            "services": services,
            "total": total,
            "filtered": len(services)
        }
    
    def get_recent_changes(
        self,
        component: Optional[str] = None,
        hours: int = 24,
        limit: int = 20
    ) -> Dict[str, Any]:
        """
        Get recent system state changes.
        
        Returns:
            {
                "changes": [
                    {
                        "timestamp": "2024-01-15T10:30:00",
                        "component": "nginx",
                        "change_type": "modified",
                        "details": {...}
                    },
                    ...
                ],
                "snapshot_context": {...}
            }
        """
        result = {
            "changes": [],
            "snapshot_context": None,
            "query": {
                "component": component,
                "hours": hours,
                "limit": limit
            }
        }
        
        # Get from database if available
        if self.database:
            try:
                filters = {}
                if component:
                    filters['component'] = component
                
                since = datetime.now() - timedelta(hours=hours)
                filters['since'] = since.isoformat()
                
                changes = self.database.get_changes(
                    limit=limit,
                    **filters
                )
                
                result["changes"] = [
                    {
                        "timestamp": c.timestamp,
                        "component": c.component,
                        "category": c.category,
                        "change_type": c.change_type,
                        "severity": c.severity,
                        "details": c.details
                    }
                    for c in changes
                ]
            except Exception as e:
                logger.error(f"Failed to get changes from database: {e}")
        
        # Add snapshot context if available
        if self.snapshot_engine and self.diff_engine:
            try:
                head = self.snapshot_engine.get_head()
                if head:
                    snapshot = self.snapshot_engine.get_snapshot(head)
                    diff = self.diff_engine.diff_from_parent(head)
                    
                    result["snapshot_context"] = {
                        "head": head[:8],
                        "timestamp": snapshot.timestamp,
                        "message": snapshot.message,
                        "diff_summary": {
                            "added": len(diff.added),
                            "removed": len(diff.removed),
                            "modified": len(diff.modified)
                        }
                    }
            except Exception as e:
                logger.error(f"Failed to get snapshot context: {e}")
        
        return result
    
    def get_snapshot_diff(self, snapshot_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get diff for a snapshot.
        
        Returns:
            {
                "snapshot_id": "abc123...",
                "parent_id": "def456...",
                "diff": {
                    "added": [...],
                    "removed": [...],
                    "modified": [...]
                }
            }
        """
        if not self.snapshot_engine or not self.diff_engine:
            return {"error": "Snapshot engine not configured"}
        
        try:
            if not snapshot_id:
                snapshot_id = self.snapshot_engine.get_head()
            
            if not snapshot_id:
                return {"error": "No snapshots exist"}
            
            snapshot = self.snapshot_engine.get_snapshot(snapshot_id)
            if not snapshot:
                return {"error": f"Snapshot {snapshot_id} not found"}
            
            diff = self.diff_engine.diff_from_parent(snapshot.snapshot_id, include_objects=True)
            
            return {
                "snapshot_id": snapshot.snapshot_id,
                "parent_id": snapshot.parent_id,
                "timestamp": snapshot.timestamp,
                "message": snapshot.message,
                "diff": diff.to_dict()
            }
            
        except Exception as e:
            return {"error": str(e)}
    
    def get_system_state(self) -> Dict[str, Any]:
        """
        Get current system state summary.
        
        Returns:
            {
                "timestamp": "2024-01-15T10:30:00",
                "hostname": "server1",
                "services_running": 150,
                "listening_ports": [22, 80, 443, ...],
                "snapshot_head": "abc123...",
                "total_snapshots": 42
            }
        """
        import socket
        import psutil
        
        result = {
            "timestamp": datetime.now().isoformat(),
            "hostname": socket.gethostname(),
            "services_running": 0,
            "listening_ports": [],
            "snapshot_head": None,
            "total_snapshots": 0
        }
        
        try:
            # Count running processes
            result["services_running"] = len(list(psutil.process_iter()))
            
            # Get listening ports
            connections = psutil.net_connections(kind='inet')
            ports = set()
            for conn in connections:
                if conn.status == 'LISTEN':
                    ports.add(conn.laddr.port)
            result["listening_ports"] = sorted(ports)
            
        except Exception as e:
            logger.error(f"Failed to get system state: {e}")
        
        # Add snapshot info
        if self.snapshot_engine:
            try:
                result["snapshot_head"] = self.snapshot_engine.get_head()
                result["total_snapshots"] = self.snapshot_engine.count_snapshots()
            except Exception as e:
                logger.error(f"Failed to get snapshot info: {e}")
        
        return result


def create_mcp_server(config=None) -> MCPServer:
    """
    Factory function to create configured MCP server.
    
    Args:
        config: Optional Config instance
        
    Returns:
        Configured MCPServer
    """
    from src.utils.config import Config
    from src.storage.object_store import ObjectStore
    from src.core.snapshot_engine import SnapshotEngine
    from src.core.diff_engine import DiffEngine
    from src.storage.database import Database
    
    if config is None:
        config = Config()
        config.ensure_directories()
    
    # Initialize components
    store_path = Path(config.vector_db_path).parent / "objects"
    db_path = str(config.database_path).replace('.db', '_snapshots.db')
    
    object_store = ObjectStore(store_path)
    snapshot_engine = SnapshotEngine(db_path, object_store)
    diff_engine = DiffEngine(snapshot_engine, object_store)
    
    database = None
    try:
        database = Database(config.database_path)
    except Exception:
        pass
    
    return MCPServer(
        snapshot_engine=snapshot_engine,
        diff_engine=diff_engine,
        database=database
    )


# MCP Protocol Handler for stdio transport
class MCPProtocolHandler:
    """
    Handle MCP protocol over stdio.
    
    Implements JSON-RPC 2.0 style communication.
    """
    
    def __init__(self, server: MCPServer):
        self.server = server
    
    def handle_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Handle a single MCP request."""
        method = request.get("method", "")
        params = request.get("params", {})
        request_id = request.get("id")
        
        if method == "initialize":
            return self._response(request_id, {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {}
                },
                "serverInfo": {
                    "name": "systemstatevcs",
                    "version": "0.1.0"
                }
            })
        
        elif method == "tools/list":
            return self._response(request_id, {
                "tools": self.server.get_tool_definitions()
            })
        
        elif method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments", {})
            result = self.server.call_tool(tool_name, arguments)
            return self._response(request_id, {
                "content": [
                    {"type": "text", "text": json.dumps(result, indent=2)}
                ]
            })
        
        else:
            return self._error(request_id, -32601, f"Method not found: {method}")
    
    def _response(self, request_id, result):
        return {"jsonrpc": "2.0", "id": request_id, "result": result}
    
    def _error(self, request_id, code, message):
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
    
    def run_stdio(self):
        """Run MCP server over stdio."""
        import sys
        
        server = create_mcp_server()
        self.server = server
        
        for line in sys.stdin:
            try:
                request = json.loads(line.strip())
                response = self.handle_request(request)
                print(json.dumps(response), flush=True)
            except json.JSONDecodeError:
                pass
            except Exception as e:
                error_response = self._error(None, -32603, str(e))
                print(json.dumps(error_response), flush=True)


def main():
    """Run MCP server."""
    handler = MCPProtocolHandler(None)
    handler.run_stdio()


if __name__ == '__main__':
    main()
