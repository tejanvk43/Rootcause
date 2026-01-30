#!/usr/bin/env python3
"""
MCP Server Startup Script for SystemStateVCS.
Starts the MCP server to expose system monitoring data to AI coding assistants.
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

# Import and run the MCP server
from src.mcp.server import main

if __name__ == "__main__":
    main()
