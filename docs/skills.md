# Legislative Intelligence Platform - Technical Skills & Stack

This document outlines the required technical skills, libraries, and frameworks utilized in building the Enterprise RAG Legislative Intelligence Platform.

## 1. Local AI & Large Language Models
- **Model Orchestration:** Managing local models and memory using **Ollama**.
- **Generative AI:** Utilizing **Qwen3-30B-A3B** (Q4_K_M) for all main generation and reasoning tasks (requires 6GB VRAM).
- **Embeddings:** Utilizing **`BGE-M3`** for dense vectorization of legal chunks (runs on CPU).
- **Reranking:** Utilizing **`BGE-Reranker-v2-m3`** as a cross-encoder to filter retrieved context (runs on CPU).

## 2. Advanced Retrieval Systems (RAG)
- **Vector Database:** Building and querying dense similarity indexes using **Qdrant** (`Distance.COSINE`).
- **Full-Text Keyword Search:** Implementing **PostgreSQL** native `tsvector` and `tsquery` with trigger-based auto-updating indexes.
- **Graph Database:** Modeling legal relationships (AMENDS, REFERENCES) and performing variable-length Cypher traversals using **Neo4j**.
- **Rank Merging:** Implementing **Reciprocal Rank Fusion (RRF)** to combine multi-modal retrieval scores.

## 3. LangGraph Orchestration & Verification
- **State Machines:** Building cyclic, state-driven execution graphs using **LangGraph** (`StateGraph`, `TypedDict`).
- **Conditional Routing:** Implementing intent dispatch (QA, Compliance, Amendment) via LangGraph conditional edges.
- **Deterministic Verification:** Building pure-Python set-difference algorithms to verify LLM citations against context windows, wired into LangGraph retry loops.

## 4. Data Processing & Ingestion
- **Document Parsing:** Processing text-based PDFs with **`pdfminer.six`** and Markdown acts.
- **Named Entity Recognition (NER):** Extracting obligations, penalties, authorities, and legal cross-references using **SpaCy** with custom Indian legal patterns.
- **Database Migrations:** Managing schema changes with **SQLAlchemy** and **Alembic**.

## 5. Frontend Engineering
- **Framework:** Building responsive, modern web interfaces with **Next.js**.
- **Features:** Developing diff views for legal amendments and citation visualization cards.
