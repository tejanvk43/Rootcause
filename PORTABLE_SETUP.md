# Portable Installation Guide

## Quick Transfer to Another System

### Method 1: Quick Setup (Recommended)

1. **Copy the folder** to the new system
2. **Run setup script**:
   ```bash
   python setup.py
   ```
3. **Follow the prompts** - it will:
   - Check Python version
   - Create virtual environment
   - Install all dependencies
   - Create necessary directories
   - Configure .env file
   - Check for Ollama

4. **Activate and run**:
   ```bash
   # Windows
   .\env\Scripts\activate
   python main.py
   
   # Linux/Mac
   source env/bin/activate
   python main.py
   ```

### Method 2: Manual Setup

#### Step 1: Copy Files

Copy these folders/files to the new system:
```
Syswhisper/
├── src/              ✓ Copy
├── docs/             ✓ Copy
├── main.py           ✓ Copy
├── cli.py            ✓ Copy
├── mcp_server.py     ✓ Copy
├── setup.py          ✓ Copy
├── requirements.txt  ✓ Copy
├── .env              ✓ Copy (if customized)
├── *.md files        ✓ Copy
├── data/             ⚪ Optional (database)
├── models/           ⚪ Optional (cached models)
├── env/              ❌ Don't copy (recreate)
├── __pycache__/      ❌ Don't copy
└── logs/             ❌ Don't copy
```

#### Step 2: Install Prerequisites

**On Windows:**
```powershell
# 1. Install Python 3.8+ from python.org

# 2. Install Ollama from ollama.ai

# 3. Start Ollama
ollama serve

# 4. Pull the model
ollama pull phi3:mini
```

**On Linux:**
```bash
# 1. Install Python 3.8+
sudo apt update
sudo apt install python3 python3-pip python3-venv

# 2. Install Ollama
curl -fsSL https://ollama.ai/install.sh | sh

# 3. Pull the model
ollama pull phi3:mini
```

#### Step 3: Setup Environment

```bash
# Create virtual environment
python -m venv env

# Activate
# Windows:
.\env\Scripts\activate
# Linux/Mac:
source env/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create directories
mkdir data logs models
```

#### Step 4: Configure

Edit `.env` file if needed:
```ini
DATABASE_PATH=./data/system_changes.db
VECTOR_DB_PATH=./data/chromadb
LLM_MODEL=phi3:mini
WEB_PORT=5000
```

#### Step 5: Run

```bash
# Capture baseline
python main.py

# Or skip baseline if already done
python main.py --skip-init

# View baseline
python cli.py show-baseline

# Run MCP server
python mcp_server.py
```

## Cloud Deployment

### Deploy to Azure VM

```bash
# SSH into VM
ssh user@your-vm-ip

# Clone or upload
git clone <your-repo>
# Or use SCP to copy files

# Run setup
cd Syswhisper
python setup.py

# Run as service (systemd)
sudo nano /etc/systemd/system/syswhisper.service
```

**Service file:**
```ini
[Unit]
Description=SystemStateRAG Monitor
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/Syswhisper
Environment="PATH=/path/to/Syswhisper/env/bin"
ExecStart=/path/to/Syswhisper/env/bin/python main.py --skip-init
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable syswhisper
sudo systemctl start syswhisper
```

### Deploy to AWS EC2

```bash
# Launch EC2 instance (Ubuntu)
# SSH in
ssh -i your-key.pem ubuntu@ec2-ip

# Setup
sudo apt update
sudo apt install python3-venv
cd /home/ubuntu
# Upload files or git clone
cd Syswhisper
python3 setup.py

# Configure security group to allow port 5000

# Run
./env/bin/python main.py
```

### Deploy with Docker

Create `Dockerfile`:
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Ollama
RUN curl -fsSL https://ollama.ai/install.sh | sh

# Copy application
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Expose port
EXPOSE 5000

# Start services
CMD ["sh", "-c", "ollama serve & python main.py"]
```

Build and run:
```bash
docker build -t syswhisper .
docker run -p 5000:5000 -v ./data:/app/data syswhisper
```

## Network Deployment

### Central Server Mode

**Server (main system):**
```bash
# Edit .env
WEB_HOST=0.0.0.0  # Allow external connections
WEB_PORT=5000

# Start
python main.py
```

**Client (other systems):**
```bash
# Point to server
export OLLAMA_HOST=http://server-ip:11434
python main.py
```

### Multi-System Setup

Monitor multiple systems:

**System 1 (Windows):**
```powershell
python main.py --port 5001
```

**System 2 (Linux):**
```bash
python main.py --port 5002
```

**Central Dashboard:**
Create `multi_system.py`:
```python
import requests

systems = [
    {"name": "Windows Server", "url": "http://10.0.0.1:5001"},
    {"name": "Linux Server", "url": "http://10.0.0.2:5002"}
]

for system in systems:
    try:
        response = requests.get(f"{system['url']}/api/current-state")
        print(f"{system['name']}: {response.json()['state']['system_info']['os']}")
    except:
        print(f"{system['name']}: Offline")
```

## Export/Import Data

### Export from Current System

```bash
# Export baseline
python cli.py export-baseline -o baseline_backup.json

# Backup database
cp data/system_changes.db backup/

# Export configuration
python setup.py  # Creates export_config.json
```

### Import to New System

```bash
# Copy baseline
cp baseline_backup.json data/

# Import to database (TODO: implement import tool)

# Use existing database
cp backup/system_changes.db data/
```

## Platform-Specific Notes

### Windows to Windows
- Copy entire folder
- Run `python setup.py`
- Works seamlessly

### Windows to Linux
- Line endings may differ (CRLF → LF)
- Run: `dos2unix *.py src/**/*.py`
- File paths use forward slashes (/)
- Some features require root (sudo)

### Linux to Windows
- Reverse line ending conversion
- Update paths in scripts
- Install pywin32: `pip install pywin32`

### Cross-Architecture (x86 to ARM)
- Recompile dependencies
- Some packages may not be available
- Test thoroughly

## Automated Transfer Script

**Windows (PowerShell):**
```powershell
# transfer.ps1
param($DestinationPath)

# Create destination
New-Item -ItemType Directory -Path $DestinationPath -Force

# Copy files
Copy-Item -Path "src", "docs", "*.py", "*.txt", "*.md", ".env" -Destination $DestinationPath -Recurse

# Create setup script
$setupScript = @"
cd $DestinationPath
python setup.py
"@

$setupScript | Out-File "$DestinationPath\run_setup.ps1"

Write-Host "Files copied to $DestinationPath"
Write-Host "Run: cd $DestinationPath; .\run_setup.ps1"
```

**Linux (bash):**
```bash
#!/bin/bash
# transfer.sh

DEST=$1

# Create destination
mkdir -p "$DEST"

# Copy files
cp -r src docs *.py *.txt *.md .env "$DEST/"

# Create setup script
cat > "$DEST/run_setup.sh" << 'EOF'
#!/bin/bash
python3 setup.py
EOF

chmod +x "$DEST/run_setup.sh"

echo "Files copied to $DEST"
echo "Run: cd $DEST && ./run_setup.sh"
```

## Verification Checklist

After setup on new system:

- [ ] Python 3.8+ installed
- [ ] Virtual environment created
- [ ] Dependencies installed (`pip list`)
- [ ] Ollama running (`ollama list`)
- [ ] phi3:mini model pulled
- [ ] Directories created (data, logs, models)
- [ ] .env file configured
- [ ] Database initializes (`python main.py`)
- [ ] Web UI accessible (http://localhost:5000)
- [ ] CLI works (`python cli.py show-baseline`)
- [ ] MCP server works (`python mcp_server.py`)

## Troubleshooting

### "Module not found"
```bash
pip install -r requirements.txt
```

### "Ollama not responding"
```bash
# Start Ollama
ollama serve

# Test
ollama list
```

### "Permission denied"
```bash
# Windows: Run as Administrator
# Linux: Use sudo
sudo python main.py
```

### Database locked
```bash
# Stop all instances
pkill -f "python main.py"

# Delete lock file
rm data/system_changes.db-journal
```

### Port in use
```bash
# Use different port
python main.py --port 5001
```

## Support

- Check logs: `logs/app.log`
- Test setup: `python setup.py`
- Verify installation: `python -c "import src; print('OK')"`
- Database check: `sqlite3 data/system_changes.db ".tables"`

## Quick Command Reference

```bash
# Setup
python setup.py

# Activate env (Windows)
.\env\Scripts\activate

# Activate env (Linux)
source env/bin/activate

# Install
pip install -r requirements.txt

# Run
python main.py
python main.py --skip-init
python main.py --port 5001

# CLI
python cli.py show-baseline
python cli.py stats
python cli.py export-baseline

# MCP
python mcp_server.py
```
