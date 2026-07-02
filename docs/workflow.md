# Enterprise RAG Orchestration Workflow

This document outlines the standard operating procedure and LangGraph execution flow for the Legislative Intelligence Platform.

## 1. Configurable Modularity
Before the workflow runs, the system reads from a centralized configuration file (e.g., `.env` or `config.yaml`). This file dictates which nodes in the LangGraph are active.
- Example: `ENABLE_RERANKER=false` will bypass the cross-encoder node.
- Example: `ENABLE_GRAPH_SEARCH=false` will skip the Neo4j retrieval node.

## 2. The LangGraph Execution Flow

### Node 1: Entry & Intent Dispatch
1. Receives the user's raw query.
2. Evaluates the intent (QA, Compliance Check, Amendment History).
3. Uses a **Conditional Edge** to dispatch to the parallel retrieval nodes.

### Node 2: Parallel Hybrid Retrieval
Executes simultaneously (if enabled in config):
- **Qdrant Node:** Embeds query using `BGE-M3` and performs dense vector search (`Distance.COSINE`).
- **Postgres Node:** Converts query using `plainto_tsquery` and performs keyword search on the `tsvector` index.
- **Neo4j Node:** Executes Cypher queries to traverse variable-length structural relationships.

### Node 3: Rank Fusion (RRF)
1. Waits for all active retrieval nodes to complete.
2. Applies Reciprocal Rank Fusion to merge the results into a single list of the top 20 chunk IDs.

### Node 4: Cross-Encoder Reranking
1. Takes the user query and the top 20 chunks.
2. Passes them through `BGE-Reranker-v2-m3` on the CPU.
3. Trims the list down to the absolute best **top 6 chunks**.

### Node 5: Context Assembly & Reasoning
1. Assembles the text of the top 6 chunks into the LLM system prompt.
2. Calls `Qwen3-30B-A3B` via Ollama.
3. Returns a JSON payload containing `{"answer": "...", "citations": ["chunk_1", "chunk_2"]}`.

### Node 6: Deterministic Citation Verification (The Guardrail)
1. Extracts the `citations` list from the LLM output.
2. Compares it against the IDs of the top 6 chunks provided in Node 5 using pure Python set math:
   `invalid = cited_ids - context_ids`
3. **Conditional Routing:**
   - If `invalid` is empty -> Proceed to **Output Node**.
   - If `invalid` is NOT empty AND `retry_count == 0` -> Route back to **Node 5 (Reasoning)** with a strict reprimand prompt. Increment `retry_count`.
   - If `invalid` is NOT empty AND `retry_count == 1` -> Proceed to **Output Node**, but force the `verified` flag to `false`.

### Node 7: Output Formatting
1. Packages the final state into the strict JSON Output Contract.
2. Returns the response to the user via FastAPI.

---

## 3. End-to-End System Architecture

Below is the industry-standard architecture diagram for the entire Legislative Intelligence Platform. It clearly separates the Offline Ingestion pipeline, the Storage Layer (Databases), and the Real-time LangGraph Orchestration pipeline.

```mermaid
graph TD
    %% Define Styles
    classDef offline fill:#34495e,stroke:#2c3e50,stroke-width:2px,color:#fff;
    classDef storage fill:#2980b9,stroke:#2471a3,stroke-width:2px,color:#fff;
    classDef cpu_model fill:#8e44ad,stroke:#732d91,stroke-width:2px,color:#fff;
    classDef gpu_model fill:#c0392b,stroke:#a93226,stroke-width:2px,color:#fff;
    classDef logic fill:#16a085,stroke:#117a65,stroke-width:2px,color:#fff;
    classDef langgraph fill:#d35400,stroke:#a04000,stroke-width:2px,color:#fff;

    %% -------------------------------------
    %% 1. OFFLINE INGESTION PIPELINE
    %% -------------------------------------
    subgraph Phase1["Phase 1: Offline Ingestion Pipeline (Python Sync)"]
        RawInput["Raw PDFs / Markdown Acts"]
        Parser("Dual Parser: pdfminer + markdown")
        Hierarchy("Hierarchy Extractor: Regex")
        NER("Entity Extractor: SpaCy Custom")
        
        RawInput --> Parser --> Hierarchy --> NER
    end

    %% -------------------------------------
    %% 2. HARDWARE-CONSTRAINED STORAGE & MODELS
    %% -------------------------------------
    subgraph Phase2["Phase 2: Data Storage & Model Execution"]
        
        %% Databases (CPU bound)
        subgraph DB["Database Layer (CPU / RAM)"]
            PG[("PostgreSQL<br>Full Text tsvector")]
            Qdrant[("Qdrant Vector DB<br>Distance.COSINE")]
            Neo4j[("Neo4j Graph DB<br>Cypher Index")]
        end
        
        %% CPU Models
        subgraph CPU["CPU-bound Models"]
            BGE_M3("BGE-M3 Embedder")
            BGE_Rerank("BGE-Reranker-v2-m3")
        end
        
        %% GPU Model
        subgraph GPU["GPU-bound Model (100% VRAM reserved)"]
            Qwen(("Qwen3-30B-A3B<br>via Ollama"))
        end
        
        NER -->|SQLAlchemy| PG
        NER --> BGE_M3 -->|qdrant-client| Qdrant
        NER -->|Cypher CREATE| Neo4j
    end

    %% -------------------------------------
    %% 3. REAL-TIME ORCHESTRATION (LANGGRAPH)
    %% -------------------------------------
    subgraph Phase3["Phase 3: Real-Time LangGraph RAG Pipeline"]
        UserQuery(["User API Query"])
        Entry{"Entry Node: Intent Dispatch"}
        
        UserQuery --> Entry
        
        %% Retrieval Nodes
        subgraph ParallelRetrieval["Parallel Retrieval (Retrieval Nodes)"]
            Node_PG["Postgres Node"]
            Node_Qdrant["Qdrant Node"]
            Node_Neo4j["Neo4j Node"]
            
            Entry -->|Condition: QA / Compliance| Node_PG & Node_Qdrant & Node_Neo4j
            
            Node_PG -.->|Query| PG
            Node_Qdrant -.->|Embed & Search| BGE_M3
            Node_Neo4j -.->|Query| Neo4j
        end
        
        %% Processing Nodes
        RRF["Fusion Node: RRF Merge to Top-20"]
        Node_PG & Node_Qdrant & Node_Neo4j --> RRF
        
        RerankNode["Reranker Node: Top-20 to Top-6"]
        RRF --> RerankNode -.->|Cross-Encode| BGE_Rerank
        
        %% Generation & Verification Loop
        Reasoning["Reasoning Node: LLM Call"]
        RerankNode --> Reasoning -.->|Generate JSON| Qwen
        
        Verify{"Citation Verification Node<br>cited_ids - context_ids"}
        Reasoning --> Verify
        
        %% The Retry Loop (Guardrail)
        RetryPrompt["Strict Retry Prompt"]
        Verify -->|FAIL & Retry=0| RetryPrompt
        RetryPrompt -->|Cyclic Edge| Reasoning
        
        %% Output Flow
        Format["Output Formatter Node"]
        FormatFail["Output Formatter Node<br>Flag: verified=false"]
        
        Verify -->|PASS| Format
        Verify -->|FAIL & Retry=1| FormatFail
        
        FinalOutput(["Return to Frontend"])
        Format & FormatFail --> FinalOutput
    end

    %% Apply Styles
    class RawInput,Parser,Hierarchy,NER offline;
    class PG,Qdrant,Neo4j storage;
    class BGE_M3,BGE_Rerank cpu_model;
    class Qwen gpu_model;
    class UserQuery,RetryPrompt,FinalOutput logic;
    class Entry,Node_PG,Node_Qdrant,Node_Neo4j,RRF,RerankNode,Reasoning,Verify,Format,FormatFail langgraph;
```
