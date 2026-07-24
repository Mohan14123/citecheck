# legAi - Legislative Intelligence Platform

An enterprise-grade legislative intelligence and analysis platform designed to ingest, parse, and provide advanced **RAG (Retrieval-Augmented Generation)** capabilities over complex legal documents and Acts (e.g., Companies Act 2013, Consumer Protection Act 2019, IT Act 2000).

## 🚀 Key Features

* **Hybrid Search Retrieval:** Intelligently combines multiple data stores to provide accurate legal answers:
  * **PostgreSQL:** `tsvector` full-text search for exact keyword matching.
  * **Qdrant:** Vector search utilizing high-dimensional BGE-M3 embeddings.
  * **Neo4j:** Knowledge Graph enabling complex Cypher traversals between Acts, Sections, Authorities, and Penalties.
* **Intelligent Ingestion Pipeline:** Dual-Parser architecture capable of parsing both PDFs and Markdown, featuring structure-aware hierarchical chunking.
* **LangGraph Orchestration:** A multi-stage reasoning pipeline featuring query rewriting, response generation, and strict citation verification.
* **BYOK Multi-Provider Architecture:** Built with a Bring-Your-Own-Key model, supporting multiple API providers (Groq, xAI Grok, OpenAI, Ollama). High computation tasks (LLM reasoning) can run in the cloud via API, while privacy-preserving embeddings and retrieval run locally on CPU.
* **Modern Interface:** Next.js-based frontend offering an interactive chat UI, document analyzer, diff viewers, and citation cards for transparent legal reasoning.

## 🛠️ Technology Stack

**Backend**
* **Framework:** FastAPI, Pydantic
* **RAG & Orchestration:** LangGraph, LangChain, Spacy
* **Embeddings & Reranking:** FlagEmbedding (BGE-M3, BGE-Reranker on Local CPU)
* **LLM Reasoning Providers:** Groq, xAI Grok, OpenAI, Ollama

**Databases**
* **Relational:** PostgreSQL + SQLAlchemy + Alembic
* **Vector:** Qdrant
* **Graph:** Neo4j

**Frontend**
* **Framework:** Next.js (React) App Router
* **Styling:** CSS Modules, Lucide React
* **Rendering:** React Markdown

## 📂 Project Structure

```
legAi/
├── backend/                  # FastAPI backend server
│   ├── app/                  # API routers, LangGraph workflow, Unified LLM client
│   ├── ingestion/            # Dual-parser and Neo4j/Qdrant/Postgres ingestion pipeline
│   ├── tests/                # Backend unit and integration tests
│   └── requirements.txt      # Python dependencies
├── frontend/                 # Next.js frontend application
│   ├── src/                  # React components, pages, and styles
│   └── package.json          # Node dependencies
├── data/                     # Raw legislative PDFs and Markdown files
├── docs/                     # Project documentation and plans
├── docker-compose.yml        # Services (PostgreSQL, Qdrant, Neo4j)
├── config.yaml               # Application configurations
└── scripts/                  # Helper scripts (e.g., seed_demo.sh)
```

## ⚙️ Getting Started

### Prerequisites
* [Docker & Docker Compose](https://docs.docker.com/get-docker/)
* [Python 3.10+](https://www.python.org/)
* [Node.js 18+](https://nodejs.org/)

### Quick Start (Demo Mode)

A single script sets up the databases, runs migrations, and ingests a sample Act (IT Act 2000).

```bash
chmod +x scripts/seed_demo.sh
./scripts/seed_demo.sh
```

### Manual Setup

#### 1. Start Infrastructure
Start the database services (PostgreSQL, Qdrant, Neo4j) via Docker Compose:
```bash
docker-compose up -d
```

#### 2. Backend Setup
Initialize a Python virtual environment and install dependencies:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows use: venv\Scripts\activate
pip install -r requirements.txt
```

#### 3. Data Ingestion
Run the ingestion pipeline to parse documents and populate the databases:
```bash
python backend/ingestion/run_ingestion.py --file data/raw/IT_Act_2000.pdf --act-id it_act_2000 --act-name "Information Technology Act, 2000" --year 2000
```
Or use the frontend admin dashboard (`/admin`) once running.

#### 4. Run the Application
**Backend:**
```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

Visit `http://localhost:3000` to access the Legislative Intelligence Platform.
Configure your LLM provider by clicking the Settings (⚙) icon and entering your API key. We recommend using a free **Groq** API key (Llama 4 Scout 17B) for high-speed, cost-free analysis.

## 📄 License
This project is licensed under the terms specified in the `LICENSE` file.
