#!/bin/bash

# Function to commit a file
commit_file() {
    local file=$1
    local message=$2
    git add "$file"
    git commit -m "$message"
}

commit_file "backend/app/main.py" "Update main to integrate LangGraph QA router"
commit_file "backend/app/models/schemas.py" "Add schema definitions for citations and API responses"
commit_file "backend/app/routers/qa.py" "Implement QA router utilizing LangGraph workflow"
commit_file "completed.md" "Update completed tasks with Phase 3 & 4"
commit_file "progress.json" "Update project tracker for Phase 3 & 4 completion"
commit_file ".github/workflows/ci.yml" "Add CI/CD GitHub Actions pipeline for testing and linting"
commit_file "backend/app/agents/citation_verification.py" "Implement deterministic citation verification using set difference"
commit_file "backend/app/agents/reasoning.py" "Implement OllamaReasoner for LLM generation with structural prompts"
commit_file "backend/app/graph/nodes/format.py" "Implement format node for final answer assembly and confidence scoring"
commit_file "backend/app/graph/nodes/fusion.py" "Implement fusion node for RRF merging of retrieval streams"
commit_file "backend/app/graph/nodes/intent.py" "Implement intent node for heuristic and LLM-based query classification"
commit_file "backend/app/graph/nodes/reasoning.py" "Implement reasoning node for calling OllamaReasoner"
commit_file "backend/app/graph/nodes/rerank.py" "Implement rerank node for cross-encoder processing"
commit_file "backend/app/graph/nodes/retrieval.py" "Implement retrieval node for parallel vector and graph searches"
commit_file "backend/app/graph/nodes/verify.py" "Implement verify node for citation validation and retry logic"
commit_file "backend/app/graph/state.py" "Define TypedDict PipelineState for LangGraph orchestrator"
commit_file "backend/app/graph/workflow.py" "Compile StateGraph connecting all QA pipeline nodes"
commit_file "backend/tests/__init__.py" "Initialize pytest test suite package"
commit_file "backend/tests/conftest.py" "Add robust mock fixtures and pipeline config overrides for testing"
commit_file "backend/tests/test_citation_verification.py" "Add tests for deterministic citation validation logic"
commit_file "backend/tests/test_format.py" "Add tests for answer formatting and confidence multi-signal scoring"
commit_file "backend/tests/test_fusion.py" "Add tests for graph fusion node"
commit_file "backend/tests/test_intent.py" "Add tests for keyword heuristics in intent classification"
commit_file "backend/tests/test_reasoning_agent.py" "Add tests for OllamaReasoner LLM context and JSON extraction"
commit_file "backend/tests/test_rerank.py" "Add tests for cross-encoder rerank node including passthrough"
commit_file "backend/tests/test_rrf_merge.py" "Add tests for core RRF merging and tie-breaker algorithms"
commit_file "backend/tests/test_state.py" "Add tests validating PipelineState typed dictionaries"
commit_file "backend/tests/test_verify.py" "Add tests for guardrail conditional edges and retry evaluation"
commit_file "backend/tests/test_workflow.py" "Add tests for graph compilation and overall node integrations"
commit_file ".agents/last_updated.md" "Update session summary with test fixes"

git push origin main
