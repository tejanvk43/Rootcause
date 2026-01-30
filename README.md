# SystemStateVCS 🖥️🔐

**Git-like Version Control for Infrastructure State + AI-powered Troubleshooting**

![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-green.svg)
![MCP](https://img.shields.io/badge/MCP-Compatible-purple.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

SystemStateVCS tracks infrastructure state changes as **content-addressed snapshots** (like Git commits), enabling version control for your system configuration, services, and network state. Combined with local RAG and MCP integration, AI coding tools can understand and query your infrastructure history.

## ✨ Features

- **Cross-Platform**: Works on Windows and Linux
- **100% Local**: No cloud APIs, everything runs on your machine
- **Real-time Monitoring**: Watches config files, services, and system events
- **Semantic Search**: Find relevant changes using natural language
- **AI Troubleshooting**: Get root cause analysis and fix suggestions
- **Timeline View**: Visual history of all system changes
- **Chat Interface**: Interactive troubleshooting assistant

## 🏗️ Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   File Monitor  │     │ Service Monitor │     │  Event Monitor  │
│   (watchdog)    │     │   (Windows/     │     │   (Event Log/   │
│                 │     │    systemd)     │     │    Journal)     │
└────────┬────────┘     └────────┬────────┘     └────────┬────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │     Change Events       │
                    │    (Normalized Schema)  │
                    └────────────┬────────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
    ┌─────────▼─────────┐ ┌─────▼─────┐ ┌─────────▼─────────┐
    │   SQLite Database │ │  Embedder │ │    ChromaDB       │
    │   (Structured)    │ │(MiniLM-L6)│ │   (Vector Store)  │
    └───────────────────┘ └───────────┘ └───────────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │   RAG Retrieval Engine  │
                    │   (Semantic Search +    │
                    │    Temporal Context)    │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │   Local LLM (phi3:mini) │
                    │   via Ollama            │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │   Flask Web UI          │
                    │   (Timeline + Chat)     │
                    └─────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites

1. **Python 3.11+**
2. **Ollama** - Download from [ollama.ai](https://ollama.ai)

### Installation

```bash
# Clone or navigate to the project
cd SystemStateRAG

# Create virtual environment (recommended)
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start Ollama (in a separate terminal)
ollama serve

# Run the model installer
python install_models.py

# Start the application
python main.py
```

### Open in Browser

Navigate to: **http://localhost:5000**

## 📖 Usage

### Timeline View (Dashboard)

The main dashboard shows a chronological timeline of all system changes:

- Filter by **category** (file, service, package, etc.)
- Filter by **severity** (info, warning, error, critical)
- Filter by **component** (nginx, mysql, etc.)
- See real-time statistics

### AI Chat Interface

Click "AI Chat" to access the troubleshooting assistant:

1. **Ask a question** like "Why did nginx fail to start?"
2. The system will:
   - Search for relevant changes using semantic search
   - Include temporal context (what happened before/after)
   - Send context to the local LLM
   - Return analysis with root cause and fix suggestions


## 🛠️ Configuration

Copy `.env.example` to `.env` and customize:

```bash
# Local LLM Model (via Ollama)
LLM_MODEL=phi3:mini

# Local Embedding Model
EMBEDDING_MODEL=all-MiniLM-L6-v2

# Database Paths
DATABASE_PATH=./data/system_changes.db
VECTOR_DB_PATH=./data/chromadb

# Flask Configuration
FLASK_HOST=0.0.0.0
FLASK_PORT=5000
```

### Supported Models

**LLM Models (via Ollama):**
- `phi3:mini` - Fastest, recommended (~2.3GB)
- `mistral:7b` - Good balance (~4.1GB)
- `llama3.1:8b` - High quality (~4.7GB)

**Embedding Models:**
- `all-MiniLM-L6-v2` - Fast, 384 dims (~80MB)
- `all-mpnet-base-v2` - Higher quality, 768 dims (~420MB)

## 📁 Project Structure

```
SystemStateRAG/
├── src/
│   ├── monitors/          # System monitoring
│   │   ├── base_monitor.py
│   │   ├── file_monitor.py
│   │   ├── windows_monitor.py
│   │   └── linux_monitor.py
│   ├── storage/           # Data storage
│   │   ├── database.py    # SQLite
│   │   └── vector_store.py # ChromaDB
│   ├── ai/                # AI components
│   │   ├── embeddings.py  # sentence-transformers
│   │   ├── retrieval.py   # RAG retrieval
│   │   └── reasoning.py   # Ollama LLM
│   ├── web/               # Flask web app
│   │   ├── app.py
│   │   ├── routes.py
│   │   └── templates/
│   └── utils/             # Utilities
│       ├── config.py
│       ├── platform_detector.py
│       └── model_manager.py
├── data/
│   └── demo_logs.json     # Demo data
├── models/                # Cached models
├── main.py               # Entry point
├── install_models.py     # Model setup
├── requirements.txt
└── README.md
```

## 🔧 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Timeline dashboard |
| `/chat` | GET | AI chat interface |
| `/api/changes` | GET | Get changes (with filters) |
| `/api/query` | POST | RAG query endpoint |
| `/api/stats` | GET | System statistics |
| `/api/system-state` | GET | Current system state |
| `/api/health` | GET | Health check |


### Query Example

```bash
curl -X POST http://localhost:5000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Why did nginx fail to start?"}'
```

## 🎯 Hackathon Optimizations



## 🔒 Privacy

Everything runs locally:
- ✅ No API calls to external services
- ✅ All models run on your machine
- ✅ Data stays in local SQLite + ChromaDB
- ✅ No telemetry or tracking

## 🤝 Contributing

Contributions welcome! Areas for improvement:

- [ ] More platform-specific monitors
- [ ] Additional LLM model support
- [ ] Custom alerting rules
- [ ] Export/import functionality
- [ ] Kubernetes support

## 📄 License

MIT License - Feel free to use in your projects!

## 🙏 Acknowledgments

- [Ollama](https://ollama.ai) - Local LLM serving
- [sentence-transformers](https://www.sbert.net/) - Text embeddings
- [ChromaDB](https://www.trychroma.com/) - Vector database
- [Flask](https://flask.palletsprojects.com/) - Web framework
- [watchdog](https://python-watchdog.readthedocs.io/) - File monitoring
- [Tailwind CSS](https://tailwindcss.com/) - Styling

---

Built with ❤️ for the AIGnite Hackathon 2026
