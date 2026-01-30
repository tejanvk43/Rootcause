"""
Test Phase 2: RL Agent + Dynamic Causal Learning + Feedback System
"""

import sys
sys.path.insert(0, '.')

from pathlib import Path

print("=" * 60)
print("🧪 PHASE 2 TEST: RL + Dynamic Learning + Feedback")
print("=" * 60)

# Test 1: RL Agent
print("\n📊 Testing RL Troubleshooting Agent...")
from src.ai.rl_agent import RLTroubleshootingAgent

rl_agent = RLTroubleshootingAgent(model_path=Path('data/test_rl_agent.pkl'))

# Test state representation
state = {
    'query': 'nginx won\'t start, connection refused on port 80',
    'components': ['nginx', 'port_80'],
    'issue_types': ['start', 'connection']
}

state_hash = rl_agent.get_state_hash(state)
print(f"  State hash: {state_hash}")

# Get suggestion
action, confidence = rl_agent.suggest_action(state)
print(f"  Suggested action: {action} (confidence: {confidence:.2f})")

# Simulate feedback
print("\n🔄 Simulating feedback loop...")
rl_agent.record_feedback(
    query_id='test1',
    action=action,
    worked=True,
    state=state,
    improvement=0.8
)

# After feedback, try again
action2, confidence2 = rl_agent.suggest_action(state, explore=False)
print(f"  After feedback: {action2} (confidence: {confidence2:.2f})")

# Get explanation
explanation = rl_agent.explain_suggestion(state, action2)
print(f"\n📝 Explanation:\n{explanation}")

# Get model stats
stats = rl_agent.get_model_stats()
print(f"\n📈 Model Stats:")
print(f"  Total states: {stats['total_states']}")
print(f"  Total experiences: {stats['total_experiences']}")
print(f"  Exploration rate: {stats['exploration_rate']:.3f}")

# Test 2: Dynamic Causal Learner
print("\n" + "=" * 60)
print("🧠 Testing Dynamic Causal Learner...")
from src.ai.dynamic_causal_learning import DynamicCausalLearner
from src.ai.causal_graph import CausalGraphEngine

causal_graph = CausalGraphEngine()
learner = DynamicCausalLearner(causal_graph_engine=causal_graph)

# Simulate change observations
from datetime import datetime, timedelta

base_time = datetime.now()
simulated_changes = [
    {'change_type': 'config_modified', 'component': 'nginx', 'timestamp': (base_time - timedelta(minutes=5)).isoformat()},
    {'change_type': 'service_restart', 'component': 'nginx', 'timestamp': (base_time - timedelta(minutes=4)).isoformat()},
    {'change_type': 'error', 'component': 'nginx', 'timestamp': (base_time - timedelta(minutes=3)).isoformat()},
    {'change_type': 'config_modified', 'component': 'mysql', 'timestamp': (base_time - timedelta(minutes=2)).isoformat()},
    {'change_type': 'service_restart', 'component': 'mysql', 'timestamp': (base_time - timedelta(minutes=1)).isoformat()},
    # Pattern repeats
    {'change_type': 'config_modified', 'component': 'nginx', 'timestamp': (base_time - timedelta(seconds=50)).isoformat()},
    {'change_type': 'error', 'component': 'nginx', 'timestamp': (base_time - timedelta(seconds=40)).isoformat()},
]

learner.observe_changes(simulated_changes)

# Get learning stats
learning_stats = learner.get_learning_stats()
print(f"  Patterns learned: {learning_stats['patterns_learned']}")
print(f"  Total observations: {learning_stats['total_observations']}")
print(f"  Discovered dependencies: {learning_stats['discovered_dependencies']}")
print(f"  Failure signatures: {learning_stats['failure_signatures']}")

if learning_stats['top_patterns']:
    print(f"\n📋 Top Patterns:")
    for p in learning_stats['top_patterns'][:3]:
        print(f"    {p['pattern']}: {p['count']}x (conf: {p['confidence']:.2f})")

# Test predictions
predictions = learner.predict_issues(simulated_changes[-3:])
print(f"\n🔮 Predictions: {len(predictions)}")
for pred in predictions[:2]:
    print(f"    • {pred['predicted_failure']} (conf: {pred['confidence']:.2f})")

# Test root cause hypothesis
failure = {'change_type': 'error', 'component': 'nginx'}
hypotheses = learner.get_root_cause_hypothesis(failure)
print(f"\n🎯 Root Cause Hypotheses: {len(hypotheses)}")
for h in hypotheses[:2]:
    print(f"    • {h['likely_cause']} (conf: {h['confidence']:.2f})")

# Test 3: Feedback Manager
print("\n" + "=" * 60)
print("💬 Testing Feedback Manager...")
from src.ai.feedback_manager import FeedbackManager, FeedbackUI

feedback_manager = FeedbackManager(rl_agent=rl_agent, storage_path=Path('data/test_feedback.json'))

# Create a feedback request
feedback_id = feedback_manager.create_feedback_request(
    query="nginx won't start",
    suggestion={'action': 'restart_service', 'confidence': 0.75},
    state=state,
    agent_response={'answer': 'Try restarting nginx'}
)
print(f"  Created feedback request: {feedback_id}")

# Get feedback prompt
prompt = feedback_manager.get_feedback_prompt(feedback_id)
print(f"  Prompt question: {prompt['question']}")
print(f"  Options: {[o['label'] for o in prompt['options']]}")

# Submit feedback
result = feedback_manager.submit_feedback(
    feedback_id=feedback_id,
    worked=True,
    rating=5,
    improvement=1.0
)
print(f"  Feedback submitted: {result['success']}")
print(f"  RL updated: {result.get('rl_updated', False)}")

# Get feedback stats
fb_stats = feedback_manager.get_feedback_stats()
print(f"\n📊 Feedback Stats:")
print(f"  Total feedback: {fb_stats['total']}")
print(f"  Success rate: {fb_stats['success_rate']:.0%}")

# Test HTML generation
html = FeedbackUI.generate_feedback_html('test-123')
print(f"\n🌐 HTML widget generated: {len(html)} chars")

# Summary
print("\n" + "=" * 60)
print("✅ PHASE 2 TEST COMPLETE!")
print("=" * 60)
print("""
Components Working:
  ✓ RLTroubleshootingAgent - Q-learning for action selection
  ✓ DynamicCausalLearner - Pattern learning from changes
  ✓ FeedbackManager - User feedback collection & RL updates
  
New API Endpoints:
  • POST /api/feedback - Submit feedback on suggestions
  • GET /api/rl-stats - Get RL agent learning stats
  • POST /api/rl-suggest - Get RL-based action suggestion
  • POST /api/learn-from-changes - Trigger dynamic learning

UI Updates:
  • Feedback buttons on every AI response
  • "What worked instead?" follow-up for failed suggestions
  • RL stats display in dashboard
""")

# Cleanup test files
import os
try:
    os.remove('data/test_rl_agent.pkl')
    os.remove('data/test_feedback.json')
except:
    pass
