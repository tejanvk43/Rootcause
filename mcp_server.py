#!/usr/bin/env python3
"""
MCP Server for System State Analysis
Provides system state, logs, and error analysis to AI coding tools.
"""

import json
import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
)

# Add src to path
import sys
sys.path.insert(0, str(Path(__file__).parent))

from src.core.state_capture import SystemStateCapture
from src.storage.database import Database
from src.utils.config import Config

# Try to import ollama for LLM integration
try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False
    logger.warning("Ollama not available - LLM integration disabled")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SystemStateMCPServer:
    """MCP Server for system state analysis and troubleshooting"""
    
    def __init__(self):
        self.server = Server("system-state-server")
        self.config = Config()
        self.state_capture = SystemStateCapture()
        self.db = Database(self.config.database_path)
        
        # LLM configuration
        self.enable_llm = OLLAMA_AVAILABLE and self.config.get('ENABLE_LOCAL_LLM', 'true').lower() == 'true'
        self.llm_model = self.config.get('LLM_MODEL', 'phi3:mini')
        self.llm_temperature = float(self.config.get('LLM_TEMPERATURE', '0.1'))
        
        # Register handlers
        self._register_handlers()
        
        logger.info(f"System State MCP Server initialized (LLM: {self.enable_llm})")
    
    def _register_handlers(self):
        """Register all tool handlers"""
        
        @self.server.list_tools()
        async def list_tools() -> list[Tool]:
            """List available tools"""
            return [
                Tool(
                    name="get_system_state",
                    description="Get current system state including services, network, processes, security, and environment",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "include_logs": {
                                "type": "boolean",
                                "description": "Include recent system logs (default: false)",
                                "default": False
                            },
                            "include_env": {
                                "type": "boolean",
                                "description": "Include environment variables (default: true)",
                                "default": True
                            }
                        }
                    }
                ),
                Tool(
                    name="get_recent_errors",
                    description="Get recent error logs from the system",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "hours": {
                                "type": "number",
                                "description": "Number of hours to look back (default: 24)",
                                "default": 24
                            },
                            "limit": {
                                "type": "number",
                                "description": "Maximum number of errors to return (default: 50)",
                                "default": 50
                            }
                        }
                    }
                ),
                Tool(
                    name="analyze_runtime_error",
                    description="Analyze a runtime error with full system context",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "error_message": {
                                "type": "string",
                                "description": "The error message or stack trace"
                            },
                            "language": {
                                "type": "string",
                                "description": "Programming language (python, node, java, etc.)",
                                "enum": ["python", "node", "java", "go", "rust", "other"]
                            },
                            "context": {
                                "type": "string",
                                "description": "Additional context about when/how the error occurred"
                            }
                        },
                        "required": ["error_message"]
                    }
                ),
                Tool(
                    name="check_service_status",
                    description="Check status of specific system services",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "service_names": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "List of service names to check"
                            }
                        },
                        "required": ["service_names"]
                    }
                ),
                Tool(
                    name="check_port_availability",
                    description="Check if specific ports are available or in use",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "ports": {
                                "type": "array",
                                "items": {"type": "number"},
                                "description": "List of port numbers to check"
                            }
                        },
                        "required": ["ports"]
                    }
                ),
                Tool(
                    name="check_compatibility",
                    description="Check system compatibility for packages and dependencies",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "package_name": {
                                "type": "string",
                                "description": "Package name to check"
                            },
                            "version": {
                                "type": "string",
                                "description": "Required version"
                            },
                            "language": {
                                "type": "string",
                                "description": "Package ecosystem (npm, pip, cargo, etc.)"
                            }
                        },
                        "required": ["package_name"]
                    }
                ),
                Tool(
                    name="diagnose_issue",
                    description="Comprehensive diagnosis of system issues with full context",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "issue_description": {
                                "type": "string",
                                "description": "Description of the issue"
                            },
                            "affected_components": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Components affected (services, ports, files, etc.)"
                            }
                        },
                        "required": ["issue_description"]
                    }
                ),
                Tool(
                    name="get_system_changes",
                    description="Get recent system changes from the database",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "hours": {
                                "type": "number",
                                "description": "Number of hours to look back (default: 24)",
                                "default": 24
                            },
                            "limit": {
                                "type": "number",
                                "description": "Maximum number of changes (default: 100)",
                                "default": 100
                            }
                        }
                    }
                ),
                Tool(
                    name="get_security_status",
                    description="Get current security status including firewall, antivirus, and open ports",
                    inputSchema={
                        "type": "object",
                        "properties": {}
                    }
                )
            ]
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: Any) -> list[TextContent]:
            """Handle tool calls"""
            try:
                if name == "get_system_state":
                    result = await self._get_system_state(arguments)
                elif name == "get_recent_errors":
                    result = await self._get_recent_errors(arguments)
                elif name == "analyze_runtime_error":
                    result = await self._analyze_runtime_error(arguments)
                elif name == "check_service_status":
                    result = await self._check_service_status(arguments)
                elif name == "check_port_availability":
                    result = await self._check_port_availability(arguments)
                elif name == "check_compatibility":
                    result = await self._check_compatibility(arguments)
                elif name == "diagnose_issue":
                    result = await self._diagnose_issue(arguments)
                elif name == "get_system_changes":
                    result = await self._get_system_changes(arguments)
                elif name == "get_security_status":
                    result = await self._get_security_status(arguments)
                else:
                    result = {"error": f"Unknown tool: {name}"}
                
                return [TextContent(
                    type="text",
                    text=json.dumps(result, indent=2)
                )]
            
            except Exception as e:
                logger.error(f"Error calling tool {name}: {e}")
                return [TextContent(
                    type="text",
                    text=json.dumps({"error": str(e)}, indent=2)
                )]
    
    async def _get_system_state(self, args: Dict) -> Dict:
        """Get current system state"""
        logger.info("Capturing system state...")
        
        include_logs = args.get("include_logs", False)
        include_env = args.get("include_env", True)
        
        # Capture state
        state = self.state_capture.capture_full_state()
        
        # Filter based on arguments
        if not include_logs:
            state.pop('logs', None)
        
        if not include_env:
            state.pop('environment', None)
        
        return {
            "status": "success",
            "timestamp": datetime.now().isoformat(),
            "state": state
        }
    
    async def _get_recent_errors(self, args: Dict) -> Dict:
        """Get recent error logs"""
        logger.info("Fetching recent errors...")
        
        hours = args.get("hours", 24)
        limit = args.get("limit", 50)
        
        errors = []
        
        # Get system logs
        logs_data = self.state_capture._capture_logs()
        
        # Parse Windows Event Log
        if 'event_log' in logs_data:
            for event in logs_data['event_log'][:limit]:
                if isinstance(event, dict) and event.get('EntryType') in ['Error', 'Warning']:
                    errors.append({
                        'timestamp': event.get('TimeGenerated'),
                        'level': event.get('EntryType'),
                        'source': event.get('Source'),
                        'message': event.get('Message', '')[:500]
                    })
        
        # Parse Linux journal
        if 'journal' in logs_data:
            for entry in logs_data['journal'][:limit]:
                if entry.get('priority') in ['3', '4']:  # Error or Warning
                    errors.append({
                        'timestamp': entry.get('timestamp'),
                        'level': 'error' if entry.get('priority') == '3' else 'warning',
                        'unit': entry.get('unit'),
                        'message': entry.get('message', '')[:500]
                    })
        
        # Get from database
        try:
            cutoff = datetime.now() - timedelta(hours=hours)
            db_changes = self.db.get_changes_since(
                cutoff.isoformat(),
                limit=limit
            )
            
            for change in db_changes:
                if 'error' in change.change_type.lower() or 'fail' in change.change_type.lower():
                    errors.append({
                        'timestamp': change.timestamp,
                        'component': change.component,
                        'type': change.change_type,
                        'details': change.details[:500]
                    })
        except Exception as e:
            logger.warning(f"Could not fetch database changes: {e}")
        
        return {
            "status": "success",
            "error_count": len(errors),
            "hours": hours,
            "errors": errors[:limit]
        }
    
    async def _analyze_runtime_error(self, args: Dict) -> Dict:
        """Analyze a runtime error with system context"""
        logger.info("Analyzing runtime error...")
        
        error_message = args.get("error_message", "")
        language = args.get("language", "unknown")
        context = args.get("context", "")
        
        # Capture current state
        state = self.state_capture.capture_full_state()
        
        # Build analysis
        analysis = {
            "error": error_message,
            "language": language,
            "context": context,
            "system_context": {},
            "potential_causes": [],
            "recommendations": [],
            "llm_analysis": None
        }
        
        # Check for common issues
        
        # Port conflicts
        if "address already in use" in error_message.lower() or "eaddrinuse" in error_message.lower():
            ports = state.get('network', {}).get('listening_ports', {})
            analysis["potential_causes"].append("Port already in use by another process")
            analysis["system_context"]["listening_ports"] = ports
            
            # Extract port number
            import re
            port_match = re.search(r':(\d+)', error_message)
            if port_match:
                port = port_match.group(1)
                if port in ports:
                    analysis["recommendations"].append(
                        f"Port {port} is used by {ports[port].get('process')} (PID: {ports[port].get('pid')}). "
                        f"Stop the process or use a different port."
                    )
        
        # Permission errors
        if "permission denied" in error_message.lower() or "access denied" in error_message.lower():
            analysis["potential_causes"].append("Insufficient permissions")
            analysis["recommendations"].append("Run with elevated privileges (sudo/administrator)")
            
            # Check security policies
            security = state.get('security', {})
            analysis["system_context"]["security_policies"] = security.get('security_policies', {})
        
        # Module not found / Import errors
        if "modulenotfounderror" in error_message.lower() or "cannot find module" in error_message.lower():
            analysis["potential_causes"].append("Missing dependency")
            analysis["recommendations"].append("Install the missing package using pip/npm/etc.")
            
            packages = state.get('packages', {})
            analysis["system_context"]["installed_packages"] = list(packages.keys())[:20]
        
        # Connection errors
        if "connection refused" in error_message.lower() or "econnrefused" in error_message.lower():
            services = state.get('services', {})
            analysis["potential_causes"].append("Service not running or unreachable")
            analysis["system_context"]["services"] = {
                k: v for k, v in services.items() if v.get('status') != 'running'
            }
            analysis["recommendations"].append("Check if the required service is running")
        
        # Memory errors
        if "out of memory" in error_message.lower() or "memoryerror" in error_message.lower():
            sys_info = state.get('system_info', {})
            analysis["potential_causes"].append("Insufficient memory")
            analysis["system_context"]["memory"] = {
                "total_gb": sys_info.get('memory_total_gb'),
                "available_gb": sys_info.get('memory_available_gb'),
                "percent_used": sys_info.get('memory_percent')
            }
            analysis["recommendations"].append(
                f"Available memory: {sys_info.get('memory_available_gb')}GB. "
                f"Consider increasing memory or optimizing code."
            )
        
        # Query local LLM for deeper analysis
        if self.enable_llm:
            analysis["llm_analysis"] = await self._query_local_llm(
                error_message, state, analysis, context
            )
        
        return {
            "status": "success",
            "analysis": analysis
        }
    
    async def _check_service_status(self, args: Dict) -> Dict:
        """Check status of specific services"""
        logger.info("Checking service status...")
        
        service_names = args.get("service_names", [])
        
        # Capture services
        all_services = self.state_capture._capture_services()
        
        result = {}
        for service_name in service_names:
            # Try exact match first
            if service_name in all_services:
                result[service_name] = all_services[service_name]
            else:
                # Try partial match
                matches = {k: v for k, v in all_services.items() if service_name.lower() in k.lower()}
                if matches:
                    result[service_name] = {
                        "status": "found_similar",
                        "matches": matches
                    }
                else:
                    result[service_name] = {
                        "status": "not_found",
                        "message": f"Service '{service_name}' not found"
                    }
        
        return {
            "status": "success",
            "services": result
        }
    
    async def _check_port_availability(self, args: Dict) -> Dict:
        """Check if ports are available"""
        logger.info("Checking port availability...")
        
        ports = args.get("ports", [])
        
        # Get listening ports
        network_state = self.state_capture._capture_network()
        listening_ports = network_state.get('listening_ports', {})
        
        result = {}
        for port in ports:
            port_str = str(port)
            if port_str in listening_ports:
                result[port] = {
                    "available": False,
                    "status": "in_use",
                    "process": listening_ports[port_str].get('process'),
                    "pid": listening_ports[port_str].get('pid')
                }
            else:
                result[port] = {
                    "available": True,
                    "status": "free"
                }
        
        return {
            "status": "success",
            "ports": result
        }
    
    async def _check_compatibility(self, args: Dict) -> Dict:
        """Check system compatibility"""
        logger.info("Checking compatibility...")
        
        package_name = args.get("package_name", "")
        version = args.get("version", "")
        language = args.get("language", "")
        
        # Get system info
        sys_info = self.state_capture._capture_system_info()
        packages = self.state_capture._capture_packages()
        
        result = {
            "package": package_name,
            "version": version,
            "language": language,
            "system": {
                "os": sys_info.get('os'),
                "os_version": sys_info.get('os_version'),
                "architecture": sys_info.get('architecture'),
                "python_version": sys_info.get('python_version')
            },
            "installed": package_name in packages,
            "installed_version": packages.get(package_name, {}).get('version') if package_name in packages else None,
            "compatible": True,  # Default assumption
            "notes": []
        }
        
        # Architecture compatibility
        if 'arm' in sys_info.get('architecture', '').lower() and language in ['python', 'npm']:
            result["notes"].append("ARM architecture may have limited package availability")
        
        # Python version checks
        if language == 'pip' and sys_info.get('python_version'):
            py_version = sys_info.get('python_version', '').split('.')
            if py_version and int(py_version[0]) < 3:
                result["notes"].append("Python 2 is deprecated. Consider upgrading to Python 3.")
        
        return {
            "status": "success",
            "compatibility": result
        }
    
    async def _diagnose_issue(self, args: Dict) -> Dict:
        """Comprehensive diagnosis"""
        logger.info("Performing comprehensive diagnosis...")
        
        issue_description = args.get("issue_description", "")
        affected_components = args.get("affected_components", [])
        
        # Capture full state
        state = self.state_capture.capture_full_state()
        
        diagnosis = {
            "issue": issue_description,
            "affected_components": affected_components,
            "timestamp": datetime.now().isoformat(),
            "findings": [],
            "system_health": {},
            "recommendations": []
        }
        
        # System health check
        sys_info = state.get('system_info', {})
        diagnosis["system_health"] = {
            "cpu_cores": sys_info.get('cpu_count'),
            "memory_percent": sys_info.get('memory_percent'),
            "disk_percent": sys_info.get('disk_percent'),
            "uptime": sys_info.get('uptime_human')
        }
        
        # Check for high resource usage
        if sys_info.get('memory_percent', 0) > 90:
            diagnosis["findings"].append("High memory usage detected (>90%)")
            diagnosis["recommendations"].append("Close unnecessary applications or increase system memory")
        
        if sys_info.get('disk_percent', 0) > 90:
            diagnosis["findings"].append("Low disk space (<10% free)")
            diagnosis["recommendations"].append("Free up disk space or increase storage")
        
        # Check services
        services = state.get('services', {})
        stopped_services = {k: v for k, v in services.items() if v.get('status') not in ['running', 'active']}
        if stopped_services:
            diagnosis["findings"].append(f"{len(stopped_services)} services are not running")
            diagnosis["system_health"]["stopped_services"] = list(stopped_services.keys())[:5]
        
        # Check security
        security = state.get('security', {})
        port_warnings = security.get('open_ports_security', {}).get('security_warnings', [])
        if port_warnings:
            diagnosis["findings"].append(f"{len(port_warnings)} security warnings detected")
            diagnosis["system_health"]["security_warnings"] = port_warnings
        
        # Include relevant state
        diagnosis["relevant_state"] = {}
        for component in affected_components:
            if component in ['service', 'services']:
                diagnosis["relevant_state"]["services"] = services
            elif component in ['port', 'ports', 'network']:
                diagnosis["relevant_state"]["network"] = state.get('network', {})
            elif component in ['file', 'files']:
                diagnosis["relevant_state"]["files"] = state.get('files', {})
        
        return {
            "status": "success",
            "diagnosis": diagnosis
        }
    
    async def _get_system_changes(self, args: Dict) -> Dict:
        """Get recent system changes"""
        logger.info("Fetching system changes...")
        
        hours = args.get("hours", 24)
        limit = args.get("limit", 100)
        
        try:
            cutoff = datetime.now() - timedelta(hours=hours)
            changes = self.db.get_changes_since(
                cutoff.isoformat(),
                limit=limit
            )
            
            changes_list = []
            for change in changes:
                changes_list.append({
                    "id": change.id,
                    "timestamp": change.timestamp,
                    "component": change.component,
                    "change_type": change.change_type,
                    "category": change.category,
                    "details": change.details[:200]
                })
            
            return {
                "status": "success",
                "change_count": len(changes_list),
                "hours": hours,
                "changes": changes_list
            }
        
        except Exception as e:
            logger.error(f"Error fetching changes: {e}")
            return {
                "status": "error",
                "error": str(e)
            }
    
    async def _get_security_status(self, args: Dict) -> Dict:
        """Get security status"""
        logger.info("Getting security status...")
        
        security_state = self.state_capture._capture_security()
        
        # Summarize
        summary = {
            "firewall": {},
            "antivirus": {},
            "user_count": len(security_state.get('users', [])),
            "security_warnings": security_state.get('open_ports_security', {}).get('security_warnings', []),
            "public_ports": security_state.get('open_ports_security', {}).get('public_ports', []),
            "well_known_services": security_state.get('open_ports_security', {}).get('well_known_services', [])
        }
        
        # Firewall summary
        firewall = security_state.get('firewall', {})
        for name, data in firewall.items():
            enabled = data.get('enabled') or data.get('status') == 'active'
            summary["firewall"][name] = "enabled" if enabled else "disabled"
        
        # Antivirus summary
        antivirus = security_state.get('antivirus', {})
        for name, data in antivirus.items():
            if 'realtime_protection' in data:
                summary["antivirus"][name] = "active" if data.get('realtime_protection') else "inactive"
            else:
                summary["antivirus"][name] = "installed"
        
        return {
            "status": "success",
            "security": summary,
            "full_state": security_state
        }
    
    async def _query_local_llm(self, error: str, state: Dict, analysis: Dict, context: str = "") -> Dict:
        """Query local LLM for deeper error analysis"""
        if not OLLAMA_AVAILABLE:
            return {"error": "Ollama not available"}
        
        logger.info(f"Querying local LLM ({self.llm_model})...")
        
        try:
            # Build comprehensive prompt
            sys_info = state.get('system_info', {})
            services = state.get('services', {})
            network = state.get('network', {})
            
            prompt = f"""You are a system diagnostics expert. Analyze this error with system context.

ERROR: {error}

SYSTEM CONTEXT:
- OS: {sys_info.get('os')} {sys_info.get('os_version')}
- Python: {sys_info.get('python_version')}
- CPU: {sys_info.get('cpu_percent')}%
- Memory: {sys_info.get('memory_percent')}% used ({sys_info.get('memory_available_gb')}GB available)
- Disk: {sys_info.get('disk_percent')}% used

RUNNING SERVICES: {len(services)} total
{', '.join([k for k, v in list(services.items())[:10] if v.get('status') == 'running'])}

NETWORK:
- Active Connections: {len(network.get('connections', []))}
- Listening Ports: {len(network.get('listening_ports', {}))}

CODE CONTEXT:
{context[:500] if context else 'Not provided'}

INITIAL ANALYSIS:
- Potential Causes: {', '.join(analysis.get('potential_causes', []))}
- Recommendations: {', '.join(analysis.get('recommendations', [])[:2])}

Provide:
1. Root cause explanation (2-3 sentences)
2. Why this happens on this system specifically
3. Step-by-step fix (3-5 steps)
4. Prevention tips
"""
            
            # Call Ollama
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: ollama.chat(
                    model=self.llm_model,
                    messages=[{'role': 'user', 'content': prompt}],
                    options={'temperature': self.llm_temperature}
                )
            )
            
            llm_response = response['message']['content']
            
            logger.info(f"LLM analysis complete ({len(llm_response)} chars)")
            
            return {
                "model": self.llm_model,
                "analysis": llm_response,
                "timestamp": datetime.now().isoformat()
            }
        
        except Exception as e:
            logger.error(f"Error querying LLM: {e}")
            return {
                "error": str(e),
                "note": "LLM analysis failed, using rule-based analysis only"
            }
    
    async def run(self):
        """Run the MCP server"""
        logger.info("Starting System State MCP Server...")
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options()
            )


async def main():
    """Main entry point"""
    server = SystemStateMCPServer()
    await server.run()


if __name__ == "__main__":
    asyncio.run(main())
