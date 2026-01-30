"""
Local LLM reasoning using Ollama.
Provides system troubleshooting capabilities using retrieved context.
"""

import logging
import subprocess
import platform
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class LocalReasoner:
    """
    Local LLM-based reasoning engine using Ollama.
    
    Uses phi3:mini (or other configured model) for analyzing
    system changes and providing troubleshooting recommendations.
    """
    
    DEFAULT_MODEL = "phi3:mini"
    
    # System prompt for troubleshooting
    SYSTEM_PROMPT = """You are an expert system administrator analyzing system changes.

Provide a CONCISE response with:
1. **Root Cause**: Most likely issue (1-2 sentences)
2. **Fix**: Specific commands or steps (3-5 bullet points max)
3. **Prevention**: One key recommendation

Be brief and actionable. Skip unnecessary details."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        temperature: float = 0.1,
        timeout: int = 60
    ):
        """
        Initialize the local reasoner.
        
        Args:
            model_name: Ollama model to use
            temperature: LLM temperature (lower = more deterministic)
            timeout: Request timeout in seconds
        """
        self.model_name = model_name
        self.temperature = temperature
        self.timeout = timeout
        self._ollama_available = None
        
        logger.info(f"LocalReasoner initialized with model: {model_name}")
    
    def check_ollama(self) -> bool:
        """
        Check if Ollama is available and the model is loaded.
        
        Returns:
            True if Ollama is ready
        """
        if self._ollama_available is not None:
            return self._ollama_available
        
        try:
            import ollama
            models = ollama.list()
            # Handle both dict formats: models['models'] or models.models
            models_list = models.get('models', []) if isinstance(models, dict) else getattr(models, 'models', [])
            
            # Extract model names - handle both dict and object attributes
            model_names = []
            for m in models_list:
                if isinstance(m, dict):
                    name = m.get('name') or m.get('model', '')
                else:
                    name = getattr(m, 'name', None) or getattr(m, 'model', '')
                if name:
                    model_names.append(name)
            
            # Check if our model is available
            model_base = self.model_name.split(':')[0]
            self._ollama_available = any(model_base in name for name in model_names)
            
            if not self._ollama_available:
                logger.warning(f"Model {self.model_name} not found. Available: {model_names}")
            else:
                logger.info(f"Ollama ready with model: {self.model_name}")
            
            return self._ollama_available
            
        except Exception as e:
            logger.error(f"Ollama check failed: {e}")
            self._ollama_available = False
            return False
    
    def _build_prompt(
        self,
        query: str,
        context: str,
        current_state: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Build the prompt for the LLM.
        
        Args:
            query: User's question
            context: Retrieved context about system changes
            current_state: Optional current system state
            
        Returns:
            Formatted prompt string
        """
        sections = []
        
        # Add current system state if available
        if current_state:
            sections.append("# Current System State")
            sections.append(f"Platform: {current_state.get('platform', 'Unknown')}")
            sections.append(f"Time: {current_state.get('timestamp', datetime.now().isoformat())}")
            
            # Key services
            services = current_state.get('services', {})
            if services:
                # Handle both dict and list formats
                if isinstance(services, dict):
                    running = [s for s, state in services.items() if isinstance(state, dict) and str(state.get('status', '')).lower() in ('running', 'active')]
                    stopped = [s for s, state in services.items() if isinstance(state, dict) and str(state.get('status', '')).lower() in ('stopped', 'inactive', 'failed')]
                elif isinstance(services, list):
                    # If list of service objects with 'name' and 'status'
                    running = [s.get('name', str(s)) for s in services if isinstance(s, dict) and str(s.get('status', '')).lower() in ('running', 'active')]
                    stopped = [s.get('name', str(s)) for s in services if isinstance(s, dict) and str(s.get('status', '')).lower() in ('stopped', 'inactive', 'failed')]
                else:
                    running = []
                    stopped = []
                
                if running:
                    sections.append(f"Running services: {', '.join(running[:10])}")
                if stopped:
                    sections.append(f"Stopped/Failed services: {', '.join(stopped[:10])}")
            
            # Open ports
            ports = current_state.get('ports', [])
            if ports:
                port_list = [str(p.get('port')) for p in ports[:10]]
                sections.append(f"Open ports: {', '.join(port_list)}")
            
            sections.append("")
        
        # Add retrieved context
        sections.append("# Relevant System Changes")
        sections.append(context)
        sections.append("")
        
        # Add user question
        sections.append("# User Question")
        sections.append(query)
        sections.append("")
        
        # Add response instructions
        sections.append("# Instructions")
        sections.append("Provide a concise 3-part answer:")
        sections.append("1. **Root Cause** (1-2 sentences)")
        sections.append("2. **Fix** (3-5 specific steps)")
        sections.append("3. **Prevention** (1 key recommendation)")
        
        return "\n".join(sections)
    
    def answer_question(
        self,
        query: str,
        relevant_changes: List[Dict[str, Any]],
        current_state: Optional[Dict[str, Any]] = None,
        context_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Answer a troubleshooting question using retrieved context.
        
        Args:
            query: User's question
            relevant_changes: List of relevant change data
            current_state: Optional current system state
            context_text: Optional pre-formatted context text
            
        Returns:
            Dictionary with answer and metadata
        """
        if not self.check_ollama():
            return {
                'success': False,
                'error': 'Ollama is not available. Please ensure Ollama is running and the model is downloaded.',
                'answer': None,
                'model': self.model_name,
            }
        
        # Build context from changes if not provided
        if context_text is None:
            context_lines = []
            for i, change in enumerate(relevant_changes[:3], 1):  # Limit to top 3
                metadata = change.get('metadata', {})
                doc = change.get('document', '')
                similarity = change.get('similarity', 0)
                
                context_lines.append(f"## Change {i} (Similarity: {similarity:.1%})")
                context_lines.append(f"- Timestamp: {metadata.get('timestamp', 'Unknown')}")
                context_lines.append(f"- Component: {metadata.get('component', 'Unknown')}")
                context_lines.append(f"- Type: {metadata.get('change_type', 'Unknown')}")
                context_lines.append(f"- Details: {doc[:200]}")  # Truncate long details
                context_lines.append("")
            
            context_text = "\n".join(context_lines)
        
        # Build the full prompt
        prompt = self._build_prompt(query, context_text, current_state)
        
        try:
            import ollama
            
            logger.info(f"Sending query to Ollama: {query[:50]}...")
            
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {'role': 'system', 'content': self.SYSTEM_PROMPT},
                    {'role': 'user', 'content': prompt}
                ],
                options={
                    'temperature': self.temperature,
                    'num_predict': 400,  # Shorter, faster responses
                    'num_ctx': 2048,  # Smaller context window
                }
            )
            
            answer = response['message']['content']
            
            logger.info("Received response from Ollama")
            
            return {
                'success': True,
                'answer': answer,
                'model': self.model_name,
                'query': query,
                'num_changes_used': len(relevant_changes),
            }
            
        except Exception as e:
            logger.error(f"Ollama query failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'answer': None,
                'model': self.model_name,
            }
    
    def quick_analysis(self, changes: List[Dict[str, Any]]) -> str:
        """
        Perform a quick analysis of changes without a specific question.
        
        Args:
            changes: List of recent changes
            
        Returns:
            Analysis summary
        """
        if not changes:
            return "No recent changes to analyze."
        
        query = "What are the key patterns or potential issues in these recent system changes?"
        
        result = self.answer_question(query, changes)
        
        if result['success']:
            return result['answer']
        else:
            return f"Analysis failed: {result.get('error', 'Unknown error')}"


def get_current_system_state() -> Dict[str, Any]:
    """
    Get the current system state.
    
    Returns:
        Dictionary with platform info, services, and ports
    """
    state = {
        'platform': platform.system(),
        'timestamp': datetime.now().isoformat(),
        'services': {},
        'ports': [],
    }
    
    current_platform = platform.system().lower()
    
    try:
        if current_platform == 'windows':
            # Windows: Use sc query and netstat
            _get_windows_state(state)
        else:
            # Linux: Use systemctl and ss
            _get_linux_state(state)
    except Exception as e:
        logger.error(f"Error getting system state: {e}")
    
    return state


def _get_windows_state(state: Dict[str, Any]) -> None:
    """Get Windows-specific system state."""
    try:
        # Get service states
        result = subprocess.run(
            ['sc', 'query', 'type=', 'service', 'state=', 'all'],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        current_service = None
        for line in result.stdout.split('\n'):
            line = line.strip()
            if line.startswith('SERVICE_NAME:'):
                current_service = line.split(':', 1)[1].strip()
            elif line.startswith('STATE') and current_service:
                state_parts = line.split()
                if len(state_parts) >= 4:
                    state['services'][current_service] = state_parts[3]
    except Exception as e:
        logger.debug(f"Failed to get Windows services: {e}")
    
    try:
        # Get open ports
        result = subprocess.run(
            ['netstat', '-ano'],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        for line in result.stdout.split('\n'):
            if 'LISTENING' in line:
                parts = line.split()
                if len(parts) >= 2:
                    addr = parts[1]
                    if ':' in addr:
                        port = addr.split(':')[-1]
                        if port.isdigit():
                            state['ports'].append({
                                'port': int(port),
                                'address': addr,
                                'pid': parts[-1] if len(parts) > 4 and parts[-1].isdigit() else None
                            })
    except Exception as e:
        logger.debug(f"Failed to get Windows ports: {e}")


def _get_linux_state(state: Dict[str, Any]) -> None:
    """Get Linux-specific system state."""
    try:
        # Get service states using systemctl
        result = subprocess.run(
            ['systemctl', 'list-units', '--type=service', '--all', '--no-pager', '--plain'],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            for line in result.stdout.split('\n'):
                parts = line.split()
                if len(parts) >= 4 and parts[0].endswith('.service'):
                    service_name = parts[0].replace('.service', '')
                    service_state = parts[3] if len(parts) > 3 else 'unknown'
                    state['services'][service_name] = service_state
    except FileNotFoundError:
        logger.debug("systemctl not found")
    except Exception as e:
        logger.debug(f"Failed to get Linux services: {e}")
    
    try:
        # Get open ports using ss
        result = subprocess.run(
            ['ss', '-tlnp'],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            for line in result.stdout.split('\n')[1:]:
                parts = line.split()
                if len(parts) >= 5:
                    local_addr = parts[3]
                    if ':' in local_addr:
                        port = local_addr.split(':')[-1]
                        if port.isdigit():
                            state['ports'].append({
                                'port': int(port),
                                'address': local_addr,
                                'process': parts[-1] if len(parts) > 5 else None
                            })
    except FileNotFoundError:
        # Try netstat as fallback
        try:
            result = subprocess.run(
                ['netstat', '-tlnp'],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if 'LISTEN' in line:
                        parts = line.split()
                        if len(parts) >= 4:
                            local_addr = parts[3]
                            if ':' in local_addr:
                                port = local_addr.split(':')[-1]
                                if port.isdigit():
                                    state['ports'].append({
                                        'port': int(port),
                                        'address': local_addr,
                                    })
        except Exception:
            pass
    except Exception as e:
        logger.debug(f"Failed to get Linux ports: {e}")


if __name__ == "__main__":
    # Test reasoning
    logging.basicConfig(level=logging.DEBUG)
    
    reasoner = LocalReasoner()
    
    print(f"Ollama available: {reasoner.check_ollama()}")
    
    # Get current state
    state = get_current_system_state()
    print(f"\nCurrent state:")
    print(f"  Platform: {state['platform']}")
    print(f"  Services: {len(state['services'])}")
    print(f"  Ports: {len(state['ports'])}")
    
    # Test with mock changes
    mock_changes = [
        {
            'metadata': {
                'timestamp': '2024-01-15T10:30:00',
                'component': 'nginx',
                'change_type': 'stopped',
            },
            'document': 'On 2024-01-15T10:30:00, the service nginx stopped. Error: port 80 already in use',
            'similarity': 0.85,
        },
        {
            'metadata': {
                'timestamp': '2024-01-15T10:29:00',
                'component': 'apache',
                'change_type': 'started',
            },
            'document': 'On 2024-01-15T10:29:00, the service apache started successfully on port 80',
            'similarity': 0.72,
        },
    ]
    
    if reasoner.check_ollama():
        result = reasoner.answer_question(
            "Why did nginx fail to start?",
            mock_changes,
            state
        )
        
        print(f"\nResult:")
        print(f"  Success: {result['success']}")
        if result['success']:
            print(f"  Answer:\n{result['answer']}")
        else:
            print(f"  Error: {result.get('error')}")
    else:
        print("\nOllama not available. Please start Ollama and download the model.")
