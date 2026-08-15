"""
SSE Streaming Router for Legislative Intelligence Platform.

POST /v1/qa/stream — Streams LangGraph execution events and (optionally) LLM tokens.
"""

import json
import logging
from typing import Optional

from fastapi import APIRouter, Request, Header
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from backend.app.graph.workflow import get_qa_graph
from backend.app.graph.state import PipelineState
import time

router = APIRouter()
logger = logging.getLogger(__name__)


class StreamRequest(BaseModel):
    query: str
    chat_history: Optional[list[dict[str, str]]] = Field(default_factory=list)
    filters: Optional[dict] = None


@router.post("/stream")
async def qa_stream(
    request: Request,
    body: StreamRequest,
    x_llm_provider: Optional[str] = Header(None, alias="X-LLM-Provider"),
    x_llm_key: Optional[str] = Header(None, alias="X-LLM-Key"),
):
    """
    Stream QA Pipeline events using Server-Sent Events (SSE).
    """
    provider = x_llm_provider or "ollama"
    api_key = x_llm_key or ""

    filters = body.filters or {}

    graph = get_qa_graph()

    initial_state: PipelineState = {
        "query": body.query,
        "chat_history": body.chat_history or [],
        "filters": filters,
        "llm_provider": provider,
        "llm_api_key": api_key,
        "retry_count": 0,
        "verified": False,
        "processing_metadata": {
            "start_time": time.time(),
        },
    }

    async def event_generator():
        # Accumulate state across all node updates so the final result
        # event contains answer/citations from reasoning + confidence from format.
        accumulated = {}

        try:
            # Yield initial event
            yield {
                "event": "status",
                "data": json.dumps(
                    {"message": "Starting pipeline...", "step": "start"}
                ),
            }

            # We use astream to yield state updates after each node
            async for step in graph.astream(initial_state, stream_mode="updates"):
                if await request.is_disconnected():
                    logger.info("Client disconnected during streaming")
                    break

                node_name = list(step.keys())[0]
                state_update = step[node_name]

                # Merge every node update into accumulated state
                accumulated.update(state_update)

                if node_name == "classify_intent":
                    intent = state_update.get("intent", "qa")
                    yield {
                        "event": "status",
                        "data": json.dumps(
                            {
                                "message": f"Classified intent: {intent}",
                                "step": node_name,
                                "intent": intent,
                            }
                        ),
                    }
                elif node_name == "retrieval":
                    yield {
                        "event": "status",
                        "data": json.dumps(
                            {
                                "message": "Retrieved relevant legal context",
                                "step": node_name,
                            }
                        ),
                    }
                elif node_name == "reasoning":
                    yield {
                        "event": "status",
                        "data": json.dumps(
                            {"message": "Generated initial response", "step": node_name}
                        ),
                    }
                elif node_name == "verify_citations":
                    verified = state_update.get("verified", False)
                    # retry_count comes from the reasoning node, read from accumulated state
                    retry_count = accumulated.get("retry_count", 0)
                    if not verified and retry_count <= 1:
                        yield {
                            "event": "status",
                            "data": json.dumps(
                                {
                                    "message": "Verification failed, retrying...",
                                    "step": "retry",
                                }
                            ),
                        }
                    else:
                        yield {
                            "event": "status",
                            "data": json.dumps(
                                {
                                    "message": "Verification complete",
                                    "step": node_name,
                                    "verified": verified,
                                }
                            ),
                        }
                elif node_name == "format_output":
                    # Final result — read answer/citations from accumulated state
                    # (they were set by the reasoning node, not format_output)
                    answer = accumulated.get("answer", "")
                    citations = accumulated.get("citations", [])
                    verified = accumulated.get("verified", False)
                    confidence = state_update.get("confidence_score", 0.0)

                    yield {
                        "event": "result",
                        "data": json.dumps(
                            {
                                "answer": answer,
                                "citations": citations,
                                "verified": verified,
                                "confidence_score": confidence,
                            }
                        ),
                    }

            # End stream
            yield {"event": "done", "data": json.dumps({"message": "Stream complete"})}

        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield {"event": "error", "data": json.dumps({"message": str(e)})}

    return EventSourceResponse(event_generator())
