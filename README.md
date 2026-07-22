# legAi - Legislative Intelligence Platform

An enterprise-grade legislative intelligence and analysis platform designed to ingest, parse, and provide advanced **RAG (Retrieval-Augmented Generation)** capabilities over complex legal documents and Acts (e.g., Companies Act 2013, Consumer Protection Act 2019, IT Act 2000).

## 🚀 Key Features

* **Hybrid Search Retrieval:** Intelligently combines multiple data stores to provide accurate legal answers:
  * **PostgreSQL:** `tsvector` full-text search for exact keyword matching.
  * **Qdrant:** Vector search utilizing high-dimensional BGE-M3 embeddings.
  * **Neo4j:** Knowledge Graph enabling complex Cypher traversals between Acts, Sections, Authorities, and Penalties.
* **Intelligent Ingestion Pipeline:** Dual-Parser architecture capable of parsing both PDFs and Markdown, featuring structure-aware hierarchical chunking.
* **LangGraph Orchestration:** A multi-stage reasoning pipeline featuring query rewriting, response generation, and strict citation verification using local LLMs.
* **Local First:** Designed to run entirely locally using open-weights models (e.g., Qwen3 via Ollama) to ensure complete data privacy for sensitive legal data.
* **Modern Interface:** Next.js-based frontend offering an interactive chat UI, diff viewers, and citation cards for transparent legal reasoning.

## 🛠️ Technology Stack

**Backend**
* **Framework:** FastAPI, Pydantic
* **RAG & Orchestration:** LangGraph, LangChain, Spacy
* **Embeddings & Reranking:** FlagEmbedding (BGE-M3, BGE-Reranker)
* **Local LLM:** Ollama (Qwen3:8b, Qwen3:1.7b, Qwen3:30b)

**Databases**
* **Relational:** PostgreSQL + SQLAlchemy + Alembic
* **Vector:** Qdrant
* **Graph:** Neo4j

**Frontend**
* **Framework:** Next.js (React)
* **Icons & Rendering:** Lucide React, React Markdown

## 📂 Project Structure

```
legAi/
├── backend/                  # FastAPI backend server
│   ├── app/                  # API routers and LangGraph reasoning agents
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
└── .env.example              # Example environment variables
```

## ⚙️ Getting Started

### Prerequisites
* [Docker & Docker Compose](https://docs.docker.com/get-docker/)
* [Python 3.10+](https://www.python.org/)
* [Node.js 18+](https://nodejs.org/)
* [Ollama](https://ollama.com/) (with `qwen3` models pulled)

### 1. Start Infrastructure
Start the database services (PostgreSQL, Qdrant, Neo4j) via Docker Compose:
```bash
docker-compose up -d
```

### 2. Environment Setup
Create a copy of the example environment file and update variables if necessary:
```bash
cp .env.example .env
```

### 3. Backend Setup
Initialize a Python virtual environment and install dependencies:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows use: venv\Scripts\activate
pip install -r requirements.txt
```

### 4. Data Ingestion
Run the background ingestion script to parse the Acts and populate the databases:
```bash
./ingest_all.sh
```

### 5. Run the Application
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

## 📄 License
This project is licensed under the terms specified in the `LICENSE` file.
