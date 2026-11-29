<div align="center">

# 🏛️ Agentic AI Assistant for Administrative Procedures

### *Ask in plain language. Get cited, trustworthy answers about administrative procedures.*

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agentic-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-Apache%202.0-green?style=for-the-badge)

[🚀 Quick Start](#-8-getting-started) •
[✨ Features](#-2-key-features) •
[🏗️ Architecture](#️-3-system-architecture) •
[📡 API](#-9-api-documentation) •
[📊 Evaluation](#-10-evaluation--performance)

</div>

---

## 📑 Table of Contents

<details>
<summary><b>Click to expand</b></summary>

1. [Overview](#-1-overview)
2. [Key Features](#-2-key-features)
3. [System Architecture](#️-3-system-architecture)
4. [Tech Stack](#️-4-tech-stack)
5. [RAG Pipeline](#-5-rag-pipeline)
6. [Agent Orchestration](#-6-agent-orchestration)
7. [Project Structure](#-7-project-structure)
8. [Getting Started](#-8-getting-started)
9. [API Documentation](#-9-api-documentation)
10. [Evaluation & Performance](#-10-evaluation--performance)
11. [Security & Guardrails](#️-11-security--guardrails)
12. [Demo & Screenshots](#-12-demo--screenshots)
13. [Limitations & Future Work](#-13-limitations--future-work)
14. [License & Author](#-14-license--author)

</details>

---

## 🎯 1. Overview

DVC Agents is a Vietnamese-language assistant for administrative procedures and questions about marriage and family law. It combines structured procedure data with legal-document retrieval to help users find relevant guidance and sources.

It is intended for citizens seeking information and editors or administrators maintaining the procedure dataset. Answers depend on the available data and should be checked against official sources.

---

## ✨ 2. Key Features

- **Conversational assistance:** routes procedure, legal, combined, small-talk, and out-of-scope requests.
- **Procedure lookup:** identifies a procedure using hybrid search, then queries structured PostgreSQL data.
- **Legal retrieval:** searches indexed legal passages and supplies evidence for the response.
- **Clarification:** asks users to select or clarify a procedure when needed and resumes the conversation.
- **Sessions and streaming:** saves chat history and sends server-sent events (SSE).
- **Data management:** editors and administrators can import, process, and publish procedures.

---

## 🏗️ 3. System Architecture

The system adopts a modular Agentic RAG architecture, using FastAPI for API services and LangGraph for stateful workflow orchestration, conditional routing, and query clarification.

![DVC Agents system architecture](system_architecture.png)

Administrative procedures and legal documents are processed and indexed in Qdrant for hybrid retrieval (Dense + BM25 + RRF). PostgreSQL stores structured data, while Groq handles query understanding and response generation.

Conversation memory is managed through LangGraph checkpoints, with optional PostgreSQL persistence. Long-term memory (Mem0 + Qdrant) is currently disabled, and optional Langfuse integration supports workflow tracing and performance monitoring.

---

## 🛠️ 4. Tech Stack

| Layer | Technology |
|---|---|
| API and validation | Python, FastAPI, Pydantic, Uvicorn |
| Agent and models | LangGraph, LangChain, Groq |
| Data and retrieval | PostgreSQL, SQLAlchemy, Alembic, Qdrant, FastEmbed |
| Ingestion | pandas, Selenium, PyMuPDF, Amazon S3 |
| Operations and evaluation | Docker, Langfuse, LangSmith, pytest |

---

## 🔬 5. RAG Pipeline

1. **Ingest:** editors import procedure lists from Excel. The processing pipeline obtains procedure PDFs and forms, uploads files to S3, and parses structured fields.
2. **Index:** structured records are stored in PostgreSQL; procedure and legal indexes are stored in Qdrant with dense and BM25 sparse vectors.
3. **Retrieve:** hybrid search combines dense and sparse results using reciprocal rank fusion. Procedure matches can be used to query structured details; legal matches provide passages and metadata.
4. **Generate:** the workflow builds context from retrieved evidence and asks the model to answer. Source availability depends on the indexed records.

Procedure ingestion follows `DRAFT → ARCHIVED → PUBLISHED`. Ordinary users are limited to published procedures; editors and administrators can access additional procedure data. See `scripts/ingestion/` for indexing and legal ingestion utilities.

---

## 🤖 6. Agent Orchestration

![LangGraph workflow](workflow_graph.png)

The graph summarizes older conversation history when needed, understands the request, and routes it to a direct reply, clarification, procedure retrieval, legal retrieval, or both retrieval branches. Retrieved context is used to produce the final answer.

Clarification can interrupt the graph with a dynamic form; `/message/chat/resume` submits the user's selection. Checkpoints are stored in memory by default, or in PostgreSQL when `LANGGRAPH_CHECKPOINT_DATABASE_URL` is set. Long-term Mem0 integration exists in the repository but is currently disabled in the workflow.

---

## 📂 7. Project Structure

```text
app/
  agents/             LangGraph workflow, state, retrieval, and SQL agent
  api/                FastAPI routes
  core/               configuration, authentication, permissions, tracing
  db/                 database session and model base
  models/             SQLAlchemy models
  schemas/            request and response schemas
  services/           user, session, and message logic
  prompts/            model prompts
migrations/versions/  Alembic revisions
scripts/ingestion/    data import, parsing, and indexing
scripts/eval/         retrieval and generation evaluation
tests/                automated tests
data/, forms/         datasets and document assets
```

---

## 🚀 8. Getting Started

### 8.1 Prerequisites

- Python 3.11, PostgreSQL, a Qdrant service, and a Groq API key.
- Database credentials for the application and read-only SQL agent. The database and Qdrant must contain the relevant data and indexes for meaningful answers.
- S3 credentials and browser tooling are needed for the procedure ingestion workflow.

### 8.2 Installation

From the repository directory:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 8.3 Environment configuration

Create a `.env` file in the project root using values for your own services:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
SQL_DATABASE_URL=postgresql://user:password@localhost:5432/dvc
CITIZEN_SQL_DATABASE_URL=postgresql://citizen:password@localhost:5432/dvc
STAFF_SQL_DATABASE_URL=postgresql://staff:password@localhost:5432/dvc
GROQ_API_KEY=your-groq-api-key
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=
```

Use appropriately restricted database accounts for the SQL agent. Optional settings include `LANGGRAPH_CHECKPOINT_DATABASE_URL` for persistent checkpoints, `QDRANT_COLLECTION` and `QDRANT_LEGAL_COLLECTION` for collection names, and `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` for tracing. S3 ingestion uses `AWS_BUCKET`, `AWS_DEFAULT_REGION`, and AWS credentials. Never commit secrets.

### 8.4 Database and data

```bash
alembic upgrade head
```

Use the editor ingestion endpoints described below to import and publish procedures; see `scripts/ingestion/legal.py` for legal indexing. The first application startup initializes embedding models and may need to download them. Without `QDRANT_URL`, the application uses an empty in-memory Qdrant instance for development.

### 8.5 Run

```bash
uvicorn app.main:app --reload --port 8000
```

Open [Swagger UI](http://localhost:8000/docs) or [ReDoc](http://localhost:8000/re-docs). To run the configured published image instead, use `docker compose up -d` after creating `.env`; Compose does not start PostgreSQL or Qdrant. To build locally, run `docker build -t dvc-agents .`.

---

## 📡 9. API Documentation

The API has no `/api/v1` prefix by default. See `/docs` for complete schemas and authorization details.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/healthcheck` | Health check |
| POST | `/auth/register`, `/auth/login` | Register and obtain a bearer token |
| GET, PATCH | `/user/me`, `/user` | Read or update the current user |
| POST, GET | `/chat/new`, `/chat` | Create or list chat sessions |
| GET, DELETE | `/chat/{session_id}` | Read or delete a session |
| POST | `/message/chat` | Send a message and receive SSE |
| POST | `/message/chat/resume` | Submit a clarification form and resume SSE |
| POST | `/procedures/check-and-import`, `/procedures/process-drafts`, `/procedures/publish` | Editor/admin ingestion and publishing |

Login accepts form fields `username` (email) and `password`. After logging in and creating a session, send a message with its UUID:

```bash
curl -N -X POST http://localhost:8000/message/chat \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"idchatsession":"<session-uuid>","msgcontent":"Tôi cần giấy tờ gì để đăng ký kết hôn?"}'
```

The response is an event stream, which may include a clarification form. Use the returned request ID and form values with the resume endpoint.

---

## 📊 10. Evaluation & Performance

![Retrieval recall at different k values](recall@k-retrieval.png)

---

## 🛡️ 11. Security & Guardrails

- Authentication uses bearer JWTs; passwords are hashed and password changes invalidate older tokens.
- Registration assigns the user role. Administrative user operations and ingestion endpoints enforce role checks; session access is scoped to the current user.
- The SQL agent uses separate citizen and staff database URLs, a restricted table list, read-only transactions, and a statement timeout. Database permissions must also be configured appropriately.
- Prompts instruct the assistant to ground answers in available evidence and handle out-of-scope questions. These instructions do not guarantee correctness or prevent every prompt injection.
- Configure a strong `SECRET_KEY` and protect credentials and sensitive conversation data. The application does not enforce a minimum secret length at startup.

---

## 🎬 12. Demo & Screenshots

The workflow diagram appears in [Agent Orchestration](#-6-agent-orchestration), and the retrieval chart appears in [Evaluation & Performance](#-10-evaluation--performance). The repository also includes `app/agents/streaming.html` as a streaming example. Interactive API requests can be tried through `/docs`.

---

## 🔭 13. Limitations & Future Work

- Coverage and freshness depend on the procedure and legal data loaded into PostgreSQL and Qdrant.
- The workflow is designed around Vietnamese administrative procedures and marriage and family law; generated answers can still be incomplete or incorrect.
- The default in-memory checkpointer does not survive application restarts, and long-term memory is disabled.
- Clarification is implemented, but a staff approval or escalation workflow is not currently provided.
- Potential improvements include automated source updates, broader legal coverage, stronger answer evaluation, and production monitoring.

---

## 📜 14. License & Author

The repository includes the [Apache License 2.0](LICENSE). Author and contributor details are not specified in the repository.
