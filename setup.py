"""
Portable Setup Script for SystemStateRAG
Prepares the system for installation on a new machine
"""

import os
import sys
import json
import shutil
import subprocess
from pathlib import Path


def print_header(text):
    """Print a formatted header"""
    print("\n" + "="*60)
    print(f"  {text}")
    print("="*60)


def check_python_version():
    """Check if Python version is compatible"""
    print_header("Checking Python Version")
    
    version = sys.version_info
    print(f"Python version: {version.major}.{version.minor}.{version.micro}")
    
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        print("❌ Python 3.8 or higher is required!")
        print("   Download from: https://www.python.org/downloads/")
        return False
    
    print("✓ Python version compatible")
    return True


def create_virtual_environment():
    """Create virtual environment"""
    print_header("Creating Virtual Environment")
    
    venv_path = Path("env")
    
    if venv_path.exists():
        print("⚠ Virtual environment already exists")
        response = input("Recreate? (y/n): ").lower()
        if response == 'y':
            shutil.rmtree(venv_path)
        else:
            print("✓ Using existing virtual environment")
            return True
    
    try:
        subprocess.run([sys.executable, "-m", "venv", "env"], check=True)
        print("✓ Virtual environment created")
        return True
    except subprocess.CalledProcessError:
        print("❌ Failed to create virtual environment")
        return False


def get_pip_command():
    """Get the pip command for current platform"""
    if sys.platform == "win32":
        return str(Path("env/Scripts/pip.exe"))
    else:
        return str(Path("env/bin/pip"))


def install_dependencies():
    """Install required packages"""
    print_header("Installing Dependencies")
    
    pip_cmd = get_pip_command()
    
    if not Path(pip_cmd).exists():
        print("❌ pip not found in virtual environment")
        return False
    
    try:
        # Upgrade pip
        print("Upgrading pip...")
        subprocess.run([pip_cmd, "install", "--upgrade", "pip"], check=True)
        
        # Install requirements
        print("Installing packages...")
        subprocess.run([pip_cmd, "install", "-r", "requirements.txt"], check=True)
        
        print("✓ Dependencies installed")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install dependencies: {e}")
        return False


def create_directories():
    """Create required directories"""
    print_header("Creating Directories")
    
    directories = [
        "data",
        "data/chromadb",
        "data/objects",
        "logs",
        "models"
    ]
    
    for directory in directories:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        print(f"✓ {directory}/")
    
    return True


def create_env_file():
    """Create .env configuration file"""
    print_header("Creating Configuration")
    
    env_path = Path(".env")
    
    if env_path.exists():
        print("⚠ .env file already exists")
        response = input("Overwrite? (y/n): ").lower()
        if response != 'y':
            print("✓ Using existing .env")
            return True
    
    default_env = """# SystemStateRAG Configuration

# Database
DATABASE_PATH=./data/system_changes.db

# Vector Store
VECTOR_DB_PATH=./data/chromadb

# Models
MODELS_DIR=./models
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
LLM_MODEL=phi3:mini

# Ollama
OLLAMA_HOST=http://localhost:11434

# Web Server
WEB_HOST=0.0.0.0
WEB_PORT=5000

# Monitoring
DEBOUNCE_SECONDS=5
EMBEDDING_INTERVAL=60

# Logging
LOG_LEVEL=INFO
"""
    
    env_path.write_text(default_env)
    print("✓ .env file created")
    return True


def check_ollama():
    """Check if Ollama is installed"""
    print_header("Checking Ollama")
    
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            timeout=5
        )
        
        if result.returncode == 0:
            print("✓ Ollama is installed")
            
            # Check for phi3:mini
            if "phi3:mini" in result.stdout:
                print("✓ phi3:mini model is available")
            else:
                print("⚠ phi3:mini model not found")
                print("\nTo install:")
                print("  ollama pull phi3:mini")
            
            return True
        else:
            print("❌ Ollama not responding")
            return False
    
    except FileNotFoundError:
        print("❌ Ollama is not installed")
        print("\nInstall Ollama:")
        print("  1. Download from: https://ollama.ai")
        print("  2. Install and start Ollama")
        print("  3. Run: ollama pull phi3:mini")
        return False
    except subprocess.TimeoutExpired:
        print("❌ Ollama timeout")
        return False


def export_configuration():
    """Export current configuration for transfer"""
    print_header("Export Configuration")
    
    config = {
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": sys.platform,
        "timestamp": Path("data/system_changes.db").stat().st_mtime if Path("data/system_changes.db").exists() else None,
        "instructions": {
            "1": "Copy entire Syswhisper folder to new system",
            "2": "Run: python setup.py",
            "3": "Activate environment: .\\env\\Scripts\\activate (Windows) or source env/bin/activate (Linux)",
            "4": "Run: python main.py"
        }
    }
    
    export_path = Path("export_config.json")
    export_path.write_text(json.dumps(config, indent=2))
    
    print(f"✓ Configuration exported to: {export_path}")
    print("\nTo transfer to another system:")
    print("  1. Copy the entire folder")
    print("  2. Run setup.py on the new system")
    return True


def create_portable_package():
    """Create a portable package"""
    print_header("Creating Portable Package")
    
    print("\nFiles to copy to new system:")
    print("  ✓ All .py files")
    print("  ✓ requirements.txt")
    print("  ✓ .env (if customized)")
    print("  ✓ src/ folder")
    print("  ✓ docs/ folder")
    
    print("\nOptional (if you want to preserve data):")
    print("  ⚪ data/ folder (database and vector store)")
    print("  ⚪ models/ folder (cached models)")
    
    print("\nDO NOT copy:")
    print("  ❌ env/ folder (recreate on new system)")
    print("  ❌ __pycache__/ folders")
    print("  ❌ logs/ folder")
    
    response = input("\nCreate ZIP package? (y/n): ").lower()
    if response == 'y':
        try:
            import zipfile
            
            zip_path = Path(f"SystemStateRAG_Portable.zip")
            
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # Add essential files
                for pattern in ['*.py', '*.txt', '*.md', '.env']:
                    for file in Path('.').glob(pattern):
                        if file.name != 'setup.py':
                            zipf.write(file)
                
                # Add src folder
                for file in Path('src').rglob('*.py'):
                    zipf.write(file)
                
                # Add docs
                if Path('docs').exists():
                    for file in Path('docs').rglob('*'):
                        if file.is_file():
                            zipf.write(file)
            
            print(f"✓ Portable package created: {zip_path}")
            print(f"  Size: {zip_path.stat().st_size / (1024*1024):.2f} MB")
        except Exception as e:
            print(f"❌ Failed to create package: {e}")
    
    return True


def print_next_steps():
    """Print next steps"""
    print_header("Setup Complete!")
    
    print("\n📋 Next Steps:")
    print("\n1. Activate virtual environment:")
    if sys.platform == "win32":
        print("   .\\env\\Scripts\\activate")
    else:
        print("   source env/bin/activate")
    
    print("\n2. Start Ollama (if not running):")
    print("   ollama serve")
    
    print("\n3. Pull the AI model:")
    print("   ollama pull phi3:mini")
    
    print("\n4. Run the application:")
    print("   python main.py")
    
    print("\n5. Or use MCP server:")
    print("   python mcp_server.py")
    
    print("\n6. View baseline:")
    print("   python cli.py show-baseline")
    
    print("\n📦 To use on another system:")
    print("   1. Copy entire folder to new system")
    print("   2. Run: python setup.py")
    print("   3. Follow steps above")
    
    print("\n📚 Documentation:")
    print("   - QUICKSTART_BASELINE.md - System state capture")
    print("   - QUICKSTART_MCP.md - MCP integration")
    print("   - MCP_INTEGRATION.md - Detailed MCP guide")


def main():
    """Main setup function"""
    print_header("SystemStateRAG Portable Setup")
    print("This script will prepare SystemStateRAG for use on any system")
    
    # Check Python version
    if not check_python_version():
        sys.exit(1)
    
    # Create virtual environment
    if not create_virtual_environment():
        sys.exit(1)
    
    # Install dependencies
    if not install_dependencies():
        sys.exit(1)
    
    # Create directories
    if not create_directories():
        sys.exit(1)
    
    # Create .env file
    if not create_env_file():
        sys.exit(1)
    
    # Check Ollama
    check_ollama()  # Non-fatal
    
    # Export configuration
    export_configuration()
    
    # Create portable package
    create_portable_package()
    
    # Print next steps
    print_next_steps()


if __name__ == "__main__":
    main()
