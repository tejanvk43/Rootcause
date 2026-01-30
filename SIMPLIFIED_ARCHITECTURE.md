# SystemStateRAG - Simplified Architecture

## Changes Made

### ✅ Removed Multi-Agent System
- Removed complex multi-agent orchestration
- Removed causal graph, fix generator, RL agent components
- Simplified to pure RAG approach

### ✅ Current State Prioritization
**New Component:** `src/utils/system_state_capture.py`

Captures real-time system state in JSON:
```json
{
  "timestamp": "2026-01-30T22:20:00",
  "platform": "windows",
  "cpu": { "usage_percent": 45, "count": 8 },
  "memory": { "usage_percent": 62, "used_mb": 8192, "total_mb": 16384 },
  "disk": [...],
  "network": {...},
  "processes": [...top 10 by CPU...],
  "services": [...running services...]
}
```

### ✅ Updated Query Flow

**Old Flow (Multi-Agent):**
```
User Query → Diagnosis Agent → Root Cause Agent → Fix Generator → Validator
```

**New Flow (Simple RAG):**
```
User Query 
  ↓
1. Capture CURRENT system state (ALWAYS)
  ↓
2. IF history enabled → Search vector DB for relevant historical changes
  ↓
3. Build context: Current State FIRST, History SECOND
  ↓
4. Send to LLM with prioritized context
  ↓
5. Return answer with current state JSON
```

### ✅ History Toggle in UI

Added user control:
- **Use History: ON** (default) - Includes historical logs
- **Use History: OFF** - Only uses current system state

### ✅ API Changes

**Endpoint:** `POST /api/query`

**Request:**
```json
{
  "query": "Why is CPU high?",
  "use_history": true,  // NEW: Optional history
  "top_k": 3
}
```

**Response:**
```json
{
  "answer": "...",
  "current_state": { /* full system state JSON */ },
  "used_history": true,
  "sources": [...],  // Only if history used
  "confidence": 0.85
}
```

### ✅ UI Improvements

**Chat Interface Changes:**
1. Removed "Multi-Agent Mode" toggle
2. Added "Use History" toggle
3. Shows current system state JSON (expandable)
4. Indicates when history was disabled
5. Separate sections for "Current State" vs "Historical Sources"

## Benefits

1. **Faster Responses** - No multi-step agent processing
2. **Real-time Awareness** - Always checks current state first
3. **User Control** - Can disable history for pure real-time analysis
4. **Transparency** - Full system state visible in JSON format
5. **Simpler** - Easier to understand and maintain

## Example Queries

### With History Enabled:
```
Q: "Why did CPU spike?"
A: Checks current CPU (45%), then searches history for CPU spikes
```

### With History Disabled:
```
Q: "What is current system status?"
A: Only looks at real-time state, ignores historical logs
```

## Files Modified

1. `src/web/routes.py` - Simplified /api/query endpoint
2. `src/web/templates/chat.html` - Removed multi-agent UI, added history toggle
3. `src/utils/system_state_capture.py` - NEW: Real-time state capture
4. `requirements.txt` - Added psutil dependency

## Running the System

```powershell
# Install dependencies
pip install psutil

# Start Flask
python main.py

# Access UI
http://localhost:5000/chat
```

## Architecture Diagram

```
┌─────────────────────────────────────────────┐
│          User Query                          │
└───────────────┬──────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────┐
│  SystemStateCapture                          │
│  ├─ CPU, Memory, Disk                        │
│  ├─ Network stats                            │
│  ├─ Top processes                            │
│  └─ Running services                         │
│  ➤ Returns JSON                              │
└───────────────┬───────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────┐
│  Context Builder                             │
│  1. Current State (ALWAYS FIRST)             │
│  2. History (IF ENABLED)                     │
└───────────────┬───────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────┐
│  RAG Pipeline                                │
│  ├─ Vector similarity search                 │
│  ├─ Retrieve relevant changes                │
│  └─ Format for LLM                           │
└───────────────┬───────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────┐
│  LLM (Ollama phi3:mini)                      │
│  ➤ Answers with context prioritization       │
└───────────────┬───────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────┐
│  Response                                    │
│  ├─ Answer text                              │
│  ├─ Current state JSON                       │
│  ├─ Historical sources (if used)             │
│  └─ Confidence score                         │
└──────────────────────────────────────────────┘
```
