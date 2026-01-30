# SystemStateRAG 🖥️🤖

**Real-time System State Analysis for AI Coding Tools**

![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-green.svg)
![MCP](https://img.shields.io/badge/MCP-Server-purple.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

SystemStateRAG captures comprehensive system state (services, network, processes, security, logs) and provides intelligent analysis through MCP (Model Context Protocol) integration. AI coding tools like Claude Desktop, Cursor, and Windsurf can now access your actual system state to provide context-aware debugging, error analysis, and solutions.

## ✨ Key Features

### 🔍 **Intelligent Error Analysis**
- Port conflict detection with process identification
- Permission error diagnosis with security context
- Missing dependency detection with environment analysis
- Connection failure analysis with service status
- Memory/performance issue detection with resource monitoring

### 🤖 **AI-Powered with Local LLM**
- Local phi3:mini model via Ollama for privacy
- Context-aware error diagnosis using system state
- Root cause analysis with system-specific solutions
- Prevention tips and code suggestions
- Two-stage AI: Local analysis + Cloud reasoning

### 🔌 **MCP Integration**
- 9 tools for AI coding assistants
- Real-time system state capture
- Works with Claude Desktop, Cursor, Windsurf
- Automatic tool invocation - just ask questions
- Privacy-first: All analysis happens locally

### 📊 **Comprehensive System Monitoring**
- CPU, Memory, Disk usage tracking
- Network connections and port monitoring
- Service status (Windows/Linux)
- Process management
- Security status (Firewall, Antivirus, UAC)
- Environment variables capture

### 🌐 **Cross-Platform**
- Windows (PowerShell, Event Log, Services)
- Linux (systemd, journalctl, ufw/firewalld)
- Automatic platform detection

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   AI Coding Tool (Claude/Cursor)            │
│                      Your Development Environment            │
└────────────────────────┬────────────────────────────────────┘
                         │ MCP Protocol
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                    MCP Server (Your PC)                      │
│  ┌────────────────┐  ┌────────────────┐  ┌───────────────┐ │
│  │ System State   │  │ Error Analysis │  │  Local LLM    │ │
│  │ Capture        │  │ & Diagnostics  │  │  (phi3:mini)  │ │
│  └────────────────┘  └────────────────┘  └───────────────┘ │
└─────────────────────────────────────────────────────────────┘
                         │
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
  ┌──────────┐    ┌──────────┐    ┌──────────┐
  │ SQLite   │    │ ChromaDB │    │  Ollama  │
  │ Database │    │  Vector  │    │  Server  │
  └──────────┘    └──────────┘    └──────────┘
```

**Flow:**
1. You code in Claude/Cursor → Error occurs
2. You ask: "Why is this failing?"
3. AI tool calls MCP server on your PC
4. MCP captures system state + queries local LLM
5. Returns diagnosis with actual system context
6. AI presents solution with real PIDs/ports/paths

## 🚀 Quick Start

### Prerequisites

- **Python 3.8+**
- **Ollama** - Download from [ollama.ai](https://ollama.ai)

### Installation

```bash
# Navigate to the project
cd Syswhisper

# Run the setup script (handles everything)
python setup.py
```

The setup script will:
- Check Python version
- Create virtual environment
- Install all dependencies
- Create necessary directories
- Configure .env file
- Check for Ollama

### Manual Setup

```bash
# Create virtual environment
python -m venv env

# Activate
# Windows:
.\env\Scripts\activate
# Linux:
source env/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Start Services

```bash
# Terminal 1: Start Ollama
ollama serve
ollama pull phi3:mini

# Terminal 2: Start MCP Server
python mcp_server.py

# Or run the main application
python main.py
```

### Configure AI Tool

**For Claude Desktop:**
Edit `%APPDATA%\Claude\claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "system-state": {
      "command": "C:\\Path\\To\\Syswhisper\\env\\Scripts\\python.exe",
      "args": ["C:\\Path\\To\\Syswhisper\\mcp_server.py"]
    }
  }
}
```

Restart Claude Desktop, then ask: "Can you check my system state?"

## 📖 Usage Examples

### Using with AI Coding Tools

After configuring MCP, use it naturally:

```
You: "Why is port 5000 already in use?"
AI: [Calls MCP] "Port 5000 is used by python.exe (PID 8432).
     Kill it: taskkill /PID 8432 /F"

You: "Why is my app slow?"
AI: [Checks system] "CPU at 95%, ChromaDB is indexing.
     Chrome using 2GB RAM. Close tabs or wait."

You: "Is my database running?"
AI: [Checks services] "Yes, MSSQLSERVER is running (PID 4532)."
```

### Command Line Tools

```bash
# View system baseline
python cli.py show-baseline

# View statistics
python cli.py stats

# Export baseline
python cli.py export-baseline -o baseline.json
```

### Web Interface

```bash
# Start web UI
python main.py

# Access at http://localhost:5000
# - Timeline view of system changes
# - AI chat interface
# - Statistics dashboard
```

## 🛠️ Configuration

Edit `.env` to customize:

```ini
# Local LLM Integration
ENABLE_LOCAL_LLM=true
LLM_MODEL=phi3:mini
LLM_TEMPERATURE=0.1

# Embedding Model
EMBEDDING_MODEL=all-MiniLM-L6-v2

# Database Paths
DATABASE_PATH=./data/system_changes.db
VECTOR_DB_PATH=./data/chromadb

# Web Server
FLASK_HOST=0.0.0.0
FLASK_PORT=5000

# Monitoring
EMBEDDING_INTERVAL=300
DEBOUNCE_SECONDS=2
```

## 🔌 MCP Tools Available

When connected to AI coding tools, 9 tools are available:

1. **get_system_state** - Full system snapshot
2. **get_recent_errors** - Recent system errors  
3. **analyze_runtime_error** - Smart error analysis
4. **check_service_status** - Service status check
5. **check_port_availability** - Port usage check
6. **check_compatibility** - System requirements
7. **diagnose_issue** - Comprehensive diagnosis
8. **get_system_changes** - Recent changes
9. **get_security_status** - Security audit

## 📁 Project Structure

```
Syswhisper/
├── src/
│   ├── core/
│   │   └── state_capture.py    # System state capture
│   ├── monitors/               # System monitoring
│   │   ├── windows_monitor.py
│   │   └── linux_monitor.py
│   ├── storage/                # Data storage
│   │   ├── database.py         # SQLite
│   │   └── vector_store.py     # ChromaDB
│   ├── ai/                     # AI components
│   │   ├── embeddings.py
│   │   ├── retrieval.py
│   │   └── reasoning.py
│   ├── web/                    # Flask web UI
│   │   ├── app.py
│   │   └── templates/
│   └── utils/
├── mcp_server.py               # MCP server
├── main.py                     # Main application
├── cli.py                      # CLI tools
├── setup.py                    # Setup script
└── workflow_demo.html          # Visual workflow demo
```

## 📚 Documentation

- **[QUICKSTART_AI_INTEGRATION.md](QUICKSTART_AI_INTEGRATION.md)** - 5-minute setup guide
- **[AI_INTEGRATION_FLOW.md](AI_INTEGRATION_FLOW.md)** - Detailed workflow explanation
- **[MCP_INTEGRATION.md](MCP_INTEGRATION.md)** - Complete MCP documentation
- **[PORTABLE_SETUP.md](PORTABLE_SETUP.md)** - Transfer to another system
- **[workflow_demo.html](workflow_demo.html)** - Interactive visual demo

## 🎯 Use Cases

### 1. Runtime Error Debugging
```
Error: "Address already in use"
→ AI checks port, finds PID, suggests kill command
```

### 2. Performance Troubleshooting
```
"My app is slow"
→ AI checks CPU/memory, identifies ChromaDB indexing
```

### 3. Security Auditing
```
"Check my security status"
→ AI reviews firewall, antivirus, open ports, policies
```

### 4. Dependency Issues
```
"ModuleNotFoundError: pandas"
→ AI checks venv, suggests pip install
```

### 5. Service Management
```
"Is my database running?"
→ AI checks services, reports status and PID
```

## 🔒 Privacy & Security

**Privacy-First Design:**
- ✅ All analysis happens on YOUR machine
- ✅ Local LLM (phi3:mini via Ollama)
- ✅ No cloud API calls for system data
- ✅ Data stays in local SQLite + ChromaDB
- ✅ No telemetry or tracking

**What Goes to Cloud:**
- Only your questions to AI coding tool (Claude/Cursor)
- Only the final answers back to you
- System state NEVER leaves your machine

## 🚀 Portable Installation

To use on another system:

```bash
# Copy entire folder to new system
# Run setup
python setup.py

# Follow prompts - it handles everything!
```

See [PORTABLE_SETUP.md](PORTABLE_SETUP.md) for details.

## 🤝 Contributing

Contributions welcome! Areas for improvement:

- Additional platform monitors (macOS, BSD)
- More LLM model support
- Custom alerting rules  
- Kubernetes/Docker monitoring
- Network device monitoring

## 📄 License

MIT License - Feel free to use in your projects!

## 🙏 Acknowledgments

- [Ollama](https://ollama.ai) - Local LLM serving
- [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) - AI tool integration
- [sentence-transformers](https://www.sbert.net/) - Text embeddings
- [ChromaDB](https://www.trychroma.com/) - Vector database
- [Flask](https://flask.palletsprojects.com/) - Web framework
- [psutil](https://github.com/giampaolo/psutil) - System monitoring

---

**Made with ❤️ for smarter AI-assisted development**

For support or questions, see the [documentation](QUICKSTART_AI_INTEGRATION.md) or open an issue.
