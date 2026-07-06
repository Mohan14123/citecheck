import json
import datetime

with open('progress.json', 'r') as f:
    data = json.load(f)

data['current_task'] = "Phase 4 - API Routers & Integration"
data['completed_tasks'].append("Phase 3: LangGraph Orchestration (StateGraph + nodes + conditional edges)")
data['completed_tasks'].append("Phase 4: Generation & Verification (Qwen3-30B + citation verification + query rewriting)")
if "Phase 3: LangGraph Orchestration (StateGraph + nodes + conditional edges)" in data['pending_tasks']:
    data['pending_tasks'].remove("Phase 3: LangGraph Orchestration (StateGraph + nodes + conditional edges)")
if "Phase 4: Generation & Verification (Qwen3-30B + citation verification + query rewriting)" in data['pending_tasks']:
    data['pending_tasks'].remove("Phase 4: Generation & Verification (Qwen3-30B + citation verification + query rewriting)")

data['last_updated_timestamp'] = datetime.datetime.now().isoformat()

with open('progress.json', 'w') as f:
    json.dump(data, f, indent=2)
