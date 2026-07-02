# Legislative Intelligence Platform — Future Changes & Roadmap

> This document tracks planned improvements, stretch goals, and long-term enhancements beyond the core Enterprise RAG migration. Items are organized by priority and domain.

---

## Post-Launch Enhancements

### Data & Corpus Expansion
- [ ] Ingest additional Indian Central Acts (GST Act 2017, RERA 2016, Banking Regulation Act)
- [ ] Ingest State-level legislation (Maharashtra, Karnataka, Delhi)
- [ ] Ingest Supreme Court and High Court judgments (SCC Online / Indian Kanoon scraping)
- [ ] Ingest subordinate legislation (Rules, Regulations, Notifications, Circulars)
- [ ] Support Akoma Ntoso XML format with FRBR URI version lineage (as shown in `lip_architecture.mermaid`)
- [ ] Automated periodic re-ingestion for newly published amendments

### Retrieval & Search Quality
- [ ] Implement BM25 via Elasticsearch/OpenSearch when corpus exceeds PostgreSQL FTS performance ceiling (CHG-017)
- [ ] Add hybrid sparse+dense retrieval using BGE-M3's multi-vector capability (colBERT-style)
- [ ] Implement learned sparse retrieval weights (SPLADE-style)
- [ ] Add query expansion using legal thesaurus / synonym mapping
- [ ] Implement user-feedback-driven relevance tuning (implicit signals from clicks, CHG-012)
- [ ] A/B testing framework for retrieval strategies

### Knowledge Graph Enhancements
- [ ] Versioned legislation support — multiple versions per section with temporal validity (CHG-013)
- [ ] Amendment chain visualization (timeline of all changes to a section)
- [ ] Cross-act relationship discovery (automatic detection of implicit references)
- [ ] Authority hierarchy graph (Ministry → Department → Registrar → Tribunal)
- [ ] Penalty severity ranking and comparison across acts

### LLM & Generation
- [ ] Upgrade to Qwen3 larger variants when hardware allows
- [ ] Implement streaming responses (SSE from LangGraph → Frontend)
- [ ] Multi-turn conversation memory (chat history context)
- [ ] Implement Chain-of-Thought reasoning with hidden scratchpad
- [ ] Fine-tune BGE-M3 on Indian legal corpus for domain-specific embeddings
- [ ] Implement IndicTrans2 translation for 22 scheduled Indian languages
- [ ] Add response formatting options (bullet points, tables, legal memo style)

### Platform & Infrastructure
- [ ] Redis/Valkey for caching layer (embeddings, retrieval results, LLM responses)
- [ ] Celery + Redis task queue for async ingestion (as shown in architecture diagram)
- [ ] Rate limiting and API key authentication (JWT → API keys)
- [ ] Request logging and analytics dashboard
- [ ] Horizontal scaling with multiple Qdrant shards
- [ ] Health monitoring and alerting (Prometheus + Grafana)
- [ ] CI/CD pipeline (GitHub Actions → Docker build → deploy)

### Frontend Enhancements
- [ ] Mobile-responsive PWA
- [ ] Dark/light theme toggle with system preference detection
- [ ] Keyboard shortcuts for power users
- [ ] Export answers as PDF / legal memo format
- [ ] Bookmark and save previous queries/answers
- [ ] Compare mode — side-by-side sections from different acts
- [ ] Interactive knowledge graph explorer (D3.js / Cytoscape.js)
- [ ] Admin dashboard with ingestion logs, system metrics, model status

### Security & Compliance
- [ ] Role-based access control (Admin, Analyst, Public)
- [ ] Audit trail for all queries and responses
- [ ] Data encryption at rest (PostgreSQL, Qdrant, Neo4j)
- [ ] HTTPS enforcement with proper certificate management
- [ ] Input sanitization and prompt injection protection

### Testing & Quality
- [ ] Comprehensive integration test suite (pytest + httpx TestClient)
- [ ] Retrieval quality benchmarks (MRR, NDCG, Recall@k on curated test set)
- [ ] Citation accuracy benchmarks (% of verified citations across test queries)
- [ ] Load testing (Locust / k6) for concurrent query handling
- [ ] Regression test suite for ingestion pipeline
- [ ] LLM output quality evaluation framework

---

## Priority Legend

| Priority | Meaning |
|---|---|
| 🔴 P0 | Required for launch — blocks core functionality |
| 🟠 P1 | High value — significantly improves user experience |
| 🟡 P2 | Nice to have — enhances platform maturity |
| 🟢 P3 | Future vision — long-term roadmap items |

---

## Change Request Tracking

| ID | Change | Priority | Status |
|---|---|---|---|
| FUT-001 | Akoma Ntoso XML ingestion | 🟠 P1 | Planned |
| FUT-002 | Streaming LLM responses (SSE) | 🟠 P1 | Planned |
| FUT-003 | Multi-turn conversation memory | 🟠 P1 | Planned |
| FUT-004 | IndicTrans2 multilingual output | 🟡 P2 | Planned |
| FUT-005 | Interactive knowledge graph explorer | 🟡 P2 | Planned |
| FUT-006 | Court judgment ingestion | 🟠 P1 | Planned |
| FUT-007 | Redis caching layer | 🟠 P1 | Planned |
| FUT-008 | Celery async ingestion queue | 🟡 P2 | Planned |
| FUT-009 | Elasticsearch/OpenSearch migration | 🟢 P3 | Planned |
| FUT-010 | Fine-tuned legal BGE-M3 | 🟢 P3 | Planned |
| FUT-011 | CI/CD pipeline | 🟡 P2 | Planned |
| FUT-012 | Versioned legislation with temporal queries | 🟠 P1 | Planned |
| FUT-013 | User feedback loop for retrieval tuning | 🟡 P2 | Planned |
| FUT-014 | PDF/memo export | 🟡 P2 | Planned |
| FUT-015 | Load testing & performance benchmarks | 🟡 P2 | Planned |
