"""Test the Multi-Agent System."""

import sys
sys.path.insert(0, '.')

from src.ai.multi_agent import OrchestratorAgent
from src.ai.causal_graph import CausalGraphEngine
from src.utils.config import Config
from src.storage.database import Database

print("=" * 60)
print("Testing Multi-Agent System")
print("=" * 60)

# Initialize
config = Config()
db = Database(config.database_path)

# Test 1: Causal Graph
print("\n1. Testing Causal Graph Engine...")
causal_graph = CausalGraphEngine(db)
stats = causal_graph.get_graph_stats()
print(f"   Nodes: {stats['nodes']}")
print(f"   Edges: {stats['edges']}")
print(f"   Edge types: {stats['edge_types']}")

# Test 2: Root Cause Analysis
print("\n2. Testing Root Cause Analysis...")
# Get some recent changes
changes = db.get_changes(limit=20)
changes_dicts = [
    {
        'id': c.id if hasattr(c, 'id') else None,
        'timestamp': c.timestamp,
        'category': c.category,
        'component': c.component,
        'change_type': c.change_type,
        'details': c.details,
        'severity': c.severity
    }
    for c in changes
]

analysis = causal_graph.find_root_cause('nginx', changes_dicts)
print(f"   Root cause for 'nginx': {analysis.get('root_cause', 'Not found')}")
print(f"   Causal chain: {analysis.get('causal_chain', [])}")
print(f"   Confidence: {analysis.get('confidence', 0):.0%}")

# Test 3: Orchestrator
print("\n3. Testing Orchestrator Agent...")
orchestrator = OrchestratorAgent(database=db, platform='windows')
agent_summary = orchestrator.get_agent_summary()
print(f"   Agents: {list(agent_summary.keys())}")

# Test 4: Full Diagnosis
print("\n4. Running Full Diagnosis...")
result = orchestrator.solve(
    query="Why won't my web server start?",
    current_state={'services': {}, 'ports': {}},
    recent_changes=changes_dicts
)

print(f"   Success: {result.get('success')}")
print(f"   Overall Confidence: {result.get('overall_confidence', 0):.0%}")
print(f"   Stages: {list(result.get('stages', {}).keys())}")

if result.get('diagnosis'):
    diag = result['stages'].get('diagnosis', {})
    issues = diag.get('data', {}).get('issues', [])
    print(f"   Diagnosis: Found {len(issues)} issue(s)")

if result.get('recommended_fix'):
    fix = result['recommended_fix']
    print(f"   Recommended Fix: {fix.get('explanation', 'None')[:100]}...")
    print(f"   Safe: {fix.get('safe')}, Reversible: {fix.get('reversible')}")

print("\n" + "=" * 60)
print("✅ Multi-Agent System Test Complete!")
print("=" * 60)
