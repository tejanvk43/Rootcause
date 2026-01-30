"""
Fix Generator - Auto-generate and validate fix scripts.
Uses templates and causal analysis to suggest safe, reversible fixes.
"""

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class FixScript:
    """Container for generated fix with metadata."""
    script: str
    undo_script: str
    safe: bool
    reversible: bool
    complexity: str  # 'low', 'medium', 'high'
    explanation: str
    warnings: List[str]
    required_permissions: List[str]


class FixGenerator:
    """
    Automatically generate fix scripts based on root cause analysis.
    
    Features:
    - Template-based generation for common issues
    - Safety validation before execution
    - Undo scripts for reversibility
    - Complexity scoring
    """
    
    # Fix templates for common issues
    TEMPLATES = {
        'installation_issue': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Installation issue - {tool}

# Check if {tool} is installed
if ! command -v {tool} &> /dev/null; then
    echo "{tool} is not installed. Installing..."
    
    # Detect package manager and install
    if command -v apt &> /dev/null; then
        sudo apt update && sudo apt install -y {package}
    elif command -v yum &> /dev/null; then
        sudo yum install -y {package}
    elif command -v dnf &> /dev/null; then
        sudo dnf install -y {package}
    else
        echo "✗ Package manager not found"
        exit 1
    fi
    
    # Verify installation
    if command -v {tool} &> /dev/null; then
        echo "✓ {tool} installed successfully"
        {tool} --version
    else
        echo "✗ Installation failed"
        exit 1
    fi
else
    echo "✓ {tool} is already installed"
    {tool} --version
fi
''',
                'undo': '''#!/bin/bash
# Undo: Remove {tool}
if command -v apt &> /dev/null; then
    sudo apt remove -y {package}
elif command -v yum &> /dev/null; then
    sudo yum remove -y {package}
fi
'''
            },
            'windows': {
                'script': '''# Fix: Installation issue - {tool}

# Check if {tool} is installed
$installed = Get-Command {tool} -ErrorAction SilentlyContinue

if (-not $installed) {{
    Write-Host "{tool} is not installed."
    Write-Host ""
    Write-Host "To install {tool}:"
    Write-Host "1. Download from: {download_url}"
    Write-Host "2. Run the installer as Administrator"
    Write-Host "3. Restart your terminal after installation"
    Write-Host ""
    Write-Host "Or use a package manager:"
    Write-Host "  - Chocolatey: choco install {package}"
    Write-Host "  - Scoop: scoop install {package}"
    Write-Host "  - winget: winget install {package}"
}} else {{
    Write-Host "✓ {tool} is already installed"
    & {tool} --version
}}
''',
                'undo': '''# Undo: Uninstall {tool}
# Manual uninstall required via Settings > Apps
'''
            }
        },
        
        'port_conflict': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Port conflict - stop conflicting service

# Stop the conflicting service
sudo systemctl stop {conflicting_service}

# Verify port is now free
if ! sudo lsof -i:{port} > /dev/null 2>&1; then
    echo "✓ Port {port} is now free"
    
    # Restart the original service
    sudo systemctl restart {target_service}
    
    if systemctl is-active --quiet {target_service}; then
        echo "✓ {target_service} is now running"
    else
        echo "✗ {target_service} failed to start"
        exit 1
    fi
else
    echo "✗ Port {port} still in use"
    exit 1
fi
''',
                'undo': '''#!/bin/bash
# Undo: Restart the stopped service
sudo systemctl start {conflicting_service}
'''
            },
            'windows': {
                'script': '''# Fix: Port conflict - stop conflicting service

# Stop the conflicting service
Stop-Service -Name "{conflicting_service}" -Force

# Wait for port to be released
Start-Sleep -Seconds 2

# Restart the original service
Restart-Service -Name "{target_service}"

# Verify
$service = Get-Service -Name "{target_service}"
if ($service.Status -eq "Running") {{
    Write-Host "✓ {target_service} is now running"
}} else {{
    Write-Host "✗ {target_service} failed to start"
    exit 1
}}
''',
                'undo': '''# Undo: Restart the stopped service
Start-Service -Name "{conflicting_service}"
'''
            }
        },
        
        'service_restart': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Restart service

sudo systemctl restart {service}

if systemctl is-active --quiet {service}; then
    echo "✓ {service} restarted successfully"
else
    echo "✗ {service} failed to restart"
    sudo journalctl -u {service} -n 20 --no-pager
    exit 1
fi
''',
                'undo': '''#!/bin/bash
# Note: Service was restarted, no undo needed
echo "Service was restarted, current state is the new state"
'''
            },
            'windows': {
                'script': '''# Fix: Restart service
Restart-Service -Name "{service}" -Force
''',
                'undo': '''# Note: Service was restarted, no undo needed
'''
            }
        },
        
        'config_revert': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Revert configuration file

# Backup current config
sudo cp {config_file} {config_file}.broken.$(date +%Y%m%d_%H%M%S)

# Restore from backup or default
if [ -f "{config_file}.bak" ]; then
    sudo cp {config_file}.bak {config_file}
    echo "✓ Restored from backup"
elif [ -f "{config_file}.default" ]; then
    sudo cp {config_file}.default {config_file}
    echo "✓ Restored from default"
else
    echo "✗ No backup found, manual fix required"
    exit 1
fi

# Restart related service
sudo systemctl restart {related_service}
''',
                'undo': '''#!/bin/bash
# Undo: Restore the "broken" config
LATEST_BROKEN=$(ls -t {config_file}.broken.* 2>/dev/null | head -1)
if [ -n "$LATEST_BROKEN" ]; then
    sudo cp "$LATEST_BROKEN" {config_file}
fi
'''
            },
            'windows': {
                'script': '''# Fix: Revert configuration file
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
Copy-Item "{config_file}" "{config_file}.broken.$timestamp"

if (Test-Path "{config_file}.bak") {{
    Copy-Item "{config_file}.bak" "{config_file}" -Force
    Write-Host "✓ Restored from backup"
}} else {{
    Write-Host "✗ No backup found"
    exit 1
}}

Restart-Service -Name "{related_service}" -Force
''',
                'undo': '''# Undo: Restore broken config
$latest = Get-ChildItem "{config_file}.broken.*" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($latest) {{ Copy-Item $latest.FullName "{config_file}" }}
'''
            }
        },
        
        'permission_fix': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Permission issue

# Set correct ownership
sudo chown {owner}:{group} {path}

# Set correct permissions
sudo chmod {mode} {path}

echo "✓ Permissions fixed for {path}"
''',
                'undo': '''#!/bin/bash
# Note: Original permissions not tracked
echo "Previous permissions not recorded"
'''
            },
            'windows': {
                'script': '''# Fix: Permission issue
$acl = Get-Acl "{path}"
$rule = New-Object System.Security.AccessControl.FileSystemAccessRule("{user}","FullControl","Allow")
$acl.SetAccessRule($rule)
Set-Acl -Path "{path}" -AclObject $acl
''',
                'undo': '''# Note: Original permissions not tracked
'''
            }
        },
        
        'clear_cache': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Clear cache and restart

# Clear system cache
sudo sync
sudo echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true

# Clear service-specific cache
if [ -d "{cache_dir}" ]; then
    sudo rm -rf {cache_dir}/*
    echo "✓ Cleared {cache_dir}"
fi

# Restart service
sudo systemctl restart {service}
''',
                'undo': '''#!/bin/bash
# Note: Cache cleared, cannot be restored
echo "Cache was cleared, this cannot be undone"
'''
            },
            'windows': {
                'script': '''# Fix: Clear cache
if (Test-Path "{cache_dir}") {{
    Remove-Item -Path "{cache_dir}\\*" -Recurse -Force
}}
Restart-Service -Name "{service}" -Force
''',
                'undo': '''# Note: Cache cleared, cannot be restored
'''
            }
        },
        
        'package_rollback': {
            'linux': {
                'script': '''#!/bin/bash
# Fix: Rollback package to previous version

# For apt-based systems
if command -v apt &> /dev/null; then
    sudo apt install {package}={version}
    
# For yum-based systems
elif command -v yum &> /dev/null; then
    sudo yum downgrade {package}-{version}
fi

echo "✓ Rolled back {package} to {version}"
''',
                'undo': '''#!/bin/bash
# Undo: Upgrade package back
sudo apt install {package} || sudo yum update {package}
'''
            },
            'windows': {
                'script': '''# Fix: Package rollback not easily automated on Windows
Write-Host "Manual rollback required via Control Panel"
''',
                'undo': '''# Undo: Reinstall package
'''
            }
        }
    }
    
    # Dangerous commands to block
    DANGEROUS_PATTERNS = [
        'rm -rf /',
        'rm -rf /*',
        'dd if=',
        'mkfs',
        'fdisk',
        ':(){:|:&};:',  # Fork bomb
        '> /dev/sda',
        'chmod -R 777 /',
        'chown -R',
        'Format-Volume',
        'Remove-Item -Recurse C:\\',
    ]
    
    def __init__(self, platform: str = 'linux'):
        self.platform = platform.lower()
        if 'win' in self.platform:
            self.platform = 'windows'
        else:
            self.platform = 'linux'
        
        logger.info(f"FixGenerator initialized for {self.platform}")
    
    def generate_fix(self, root_cause: Dict) -> Optional[FixScript]:
        """
        Generate a fix based on root cause analysis.
        
        Args:
            root_cause: Output from CausalGraphEngine.find_root_cause() or diagnosis data
        
        Returns:
            FixScript with script, undo, and metadata
        """
        cause = root_cause.get('root_cause', '')
        edge_type = root_cause.get('edge_type', '')
        chain = root_cause.get('causal_chain', [])
        evidence = root_cause.get('evidence', {})
        issue_type = root_cause.get('type', '')
        
        # Check for installation issues
        if issue_type == 'installation_issue':
            return self._generate_installation_fix(root_cause)
        
        # Determine fix type
        if edge_type == 'port_conflict':
            return self._generate_port_conflict_fix(root_cause)
        
        elif 'config' in cause.lower() or 'conf' in cause.lower():
            return self._generate_config_fix(root_cause)
        
        elif evidence.get('change_type') in ('started', 'stopped', 'failed'):
            return self._generate_service_fix(root_cause)
        
        elif 'permission' in str(evidence).lower():
            return self._generate_permission_fix(root_cause)
        
        # Default: suggest restart
        return self._generate_generic_restart(root_cause)
    
    def _generate_port_conflict_fix(self, root_cause: Dict) -> FixScript:
        """Generate fix for port conflict."""
        conflicting_service = root_cause.get('root_cause', 'unknown_service')
        port = root_cause.get('port', 'port_80').replace('port_', '')
        chain = root_cause.get('causal_chain', [])
        target_service = chain[-1] if chain else 'target_service'
        
        template = self.TEMPLATES['port_conflict'][self.platform]
        
        script = template['script'].format(
            conflicting_service=conflicting_service,
            port=port,
            target_service=target_service
        )
        
        undo = template['undo'].format(
            conflicting_service=conflicting_service
        )
        
        return FixScript(
            script=script,
            undo_script=undo,
            safe=True,
            reversible=True,
            complexity='low',
            explanation=f"Stop {conflicting_service} to free port {port}, then restart {target_service}",
            warnings=[f"This will stop {conflicting_service}"],
            required_permissions=['root' if self.platform == 'linux' else 'Administrator']
        )
    
    def _generate_service_fix(self, root_cause: Dict) -> FixScript:
        """Generate service restart fix."""
        service = root_cause.get('root_cause', 'unknown_service')
        
        template = self.TEMPLATES['service_restart'][self.platform]
        
        script = template['script'].format(service=service)
        undo = template['undo'].format(service=service)
        
        return FixScript(
            script=script,
            undo_script=undo,
            safe=True,
            reversible=False,
            complexity='low',
            explanation=f"Restart {service} to clear any stuck state",
            warnings=['Brief service interruption expected'],
            required_permissions=['root' if self.platform == 'linux' else 'Administrator']
        )
    
    def _generate_installation_fix(self, root_cause: Dict) -> FixScript:
        """Generate installation fix."""
        query = root_cause.get('query', '').lower()
        
        # Map of tools to package names and download URLs
        tool_map = {
            'npm': {'package': 'nodejs', 'tool': 'npm', 'download_url': 'https://nodejs.org'},
            'node': {'package': 'nodejs', 'tool': 'node', 'download_url': 'https://nodejs.org'},
            'python': {'package': 'python3', 'tool': 'python', 'download_url': 'https://python.org'},
            'pip': {'package': 'python3-pip', 'tool': 'pip', 'download_url': 'https://pip.pypa.io'},
            'docker': {'package': 'docker', 'tool': 'docker', 'download_url': 'https://docker.com'},
            'git': {'package': 'git', 'tool': 'git', 'download_url': 'https://git-scm.com'},
        }
        
        # Detect which tool is mentioned
        detected_tool = None
        for tool, config in tool_map.items():
            if tool in query:
                detected_tool = config
                break
        
        if not detected_tool:
            detected_tool = {'package': 'unknown', 'tool': 'unknown', 'download_url': 'N/A'}
        
        template = self.TEMPLATES['installation_issue'][self.platform]
        
        script = template['script'].format(**detected_tool)
        undo = template['undo'].format(**detected_tool)
        
        return FixScript(
            script=script,
            undo_script=undo,
            safe=True,
            reversible=True,
            complexity='low',
            explanation=f"Install or verify {detected_tool['tool']} installation",
            warnings=['May require internet connection', 'Administrator privileges required'],
            required_permissions=['root' if self.platform == 'linux' else 'Administrator']
        )
    
    def _generate_config_fix(self, root_cause: Dict) -> FixScript:
        """Generate config revert fix."""
        config_file = root_cause.get('root_cause', '/etc/unknown.conf')
        chain = root_cause.get('causal_chain', [])
        related_service = chain[-1] if chain else 'service'
        
        template = self.TEMPLATES['config_revert'][self.platform]
        
        script = template['script'].format(
            config_file=config_file,
            related_service=related_service
        )
        
        undo = template['undo'].format(config_file=config_file)
        
        return FixScript(
            script=script,
            undo_script=undo,
            safe=True,
            reversible=True,
            complexity='medium',
            explanation=f"Revert {config_file} to backup and restart {related_service}",
            warnings=['Current config will be backed up as .broken'],
            required_permissions=['root' if self.platform == 'linux' else 'Administrator']
        )
    
    def _generate_permission_fix(self, root_cause: Dict) -> FixScript:
        """Generate permission fix."""
        path = root_cause.get('evidence', {}).get('file_path', '/tmp/unknown')
        
        template = self.TEMPLATES['permission_fix'][self.platform]
        
        script = template['script'].format(
            path=path,
            owner='root',
            group='root',
            mode='644',
            user='SYSTEM'
        )
        
        undo = template['undo'].format(path=path)
        
        return FixScript(
            script=script,
            undo_script=undo,
            safe=True,
            reversible=False,
            complexity='low',
            explanation=f"Fix permissions on {path}",
            warnings=['Original permissions not tracked'],
            required_permissions=['root' if self.platform == 'linux' else 'Administrator']
        )
    
    def _generate_generic_restart(self, root_cause: Dict) -> FixScript:
        """Generate generic restart suggestion."""
        component = root_cause.get('root_cause', 'unknown')
        
        if self.platform == 'linux':
            script = f'''#!/bin/bash
# Generic fix: Restart {component}
sudo systemctl restart {component} || sudo service {component} restart
'''
            undo = '# No undo needed for restart'
        else:
            script = f'''# Generic fix: Restart {component}
Restart-Service -Name "{component}" -Force -ErrorAction SilentlyContinue
'''
            undo = '# No undo needed for restart'
        
        return FixScript(
            script=script,
            undo_script=undo,
            safe=True,
            reversible=False,
            complexity='low',
            explanation=f"Restart {component}",
            warnings=['May cause brief interruption'],
            required_permissions=['root' if self.platform == 'linux' else 'Administrator']
        )
    
    def validate_script(self, script: str) -> Dict:
        """
        Validate a fix script for safety.
        
        Returns:
            {
                'safe': bool,
                'warnings': List[str],
                'blocked_commands': List[str]
            }
        """
        result = {
            'safe': True,
            'warnings': [],
            'blocked_commands': []
        }
        
        # Check for dangerous patterns
        for pattern in self.DANGEROUS_PATTERNS:
            if pattern.lower() in script.lower():
                result['safe'] = False
                result['blocked_commands'].append(pattern)
        
        # Check for sudo/admin usage
        if 'sudo' in script or 'Administrator' in script:
            result['warnings'].append('Requires elevated privileges')
        
        # Check for destructive operations
        if 'rm -rf' in script or 'Remove-Item -Recurse' in script:
            result['warnings'].append('Contains file deletion commands')
        
        # Check for service stops
        if 'stop' in script.lower():
            result['warnings'].append('Will stop one or more services')
        
        return result
    
    def format_for_display(self, fix: FixScript) -> str:
        """Format fix for display in UI."""
        output = []
        
        output.append(f"## Recommended Fix\n")
        output.append(f"**Explanation:** {fix.explanation}\n")
        output.append(f"**Complexity:** {fix.complexity.title()}")
        output.append(f"**Safe:** {'✓ Yes' if fix.safe else '✗ No'}")
        output.append(f"**Reversible:** {'✓ Yes' if fix.reversible else '✗ No'}\n")
        
        if fix.warnings:
            output.append("**⚠️ Warnings:**")
            for w in fix.warnings:
                output.append(f"- {w}")
            output.append("")
        
        if fix.required_permissions:
            output.append(f"**Requires:** {', '.join(fix.required_permissions)}\n")
        
        output.append("### Fix Script")
        output.append(f"```{'bash' if 'bash' in fix.script else 'powershell'}")
        output.append(fix.script.strip())
        output.append("```\n")
        
        if fix.reversible and fix.undo_script.strip():
            output.append("### Undo Script")
            output.append(f"```{'bash' if 'bash' in fix.undo_script else 'powershell'}")
            output.append(fix.undo_script.strip())
            output.append("```")
        
        return "\n".join(output)
