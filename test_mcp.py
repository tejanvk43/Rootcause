#!/usr/bin/env python3
"""
Test the MCP server locally.
"""

import json
import subprocess
import sys

def test_mcp_server():
    """Test MCP server with a sample request."""
    
    # Sample MCP request
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list"
    }
    
    print("Testing MCP Server...")
    print(f"Sending: {json.dumps(request)}")
    print()
    
    # Use the virtual environment Python
    import os
    venv_python = os.path.join(os.path.dirname(__file__), "env", "Scripts", "python.exe")
    
    if not os.path.exists(venv_python):
        print(f"✗ Virtual environment Python not found at: {venv_python}")
        print("Please activate the virtual environment first: .\\env\\Scripts\\activate")
        return
    
    # Run the MCP server
    proc = subprocess.Popen(
        [venv_python, "start_mcp_server.py"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    # Send request
    stdout, stderr = proc.communicate(input=json.dumps(request) + "\n", timeout=5)
    
    if stderr:
        print("STDERR:", stderr)
    
    if stdout:
        print("Response:", stdout)
        try:
            response = json.loads(stdout.strip())
            print("\nParsed response:")
            print(json.dumps(response, indent=2))
            
            if "result" in response and "tools" in response["result"]:
                print(f"\n✓ MCP Server working! Found {len(response['result']['tools'])} tools:")
                for tool in response["result"]["tools"]:
                    print(f"  - {tool['name']}: {tool['description']}")
            else:
                print("\n✗ Unexpected response format")
        except json.JSONDecodeError:
            print("\n✗ Invalid JSON response")
    else:
        print("✗ No response from server")

if __name__ == "__main__":
    test_mcp_server()
