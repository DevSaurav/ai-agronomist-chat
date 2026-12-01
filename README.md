# Agronomist Chat Assist (prototype)

![CI](../../actions/workflows/ci.yml/badge.svg) ![Python](https://img.shields.io/badge/python-3.12+-blue) ![React](https://img.shields.io/badge/react-18-61dafb) ![Status](https://img.shields.io/badge/status-prototype-orange)

Farmers ask crop questions in a chat. An AI agent drafts a cited answer. **An agronomist reviews, edits and approves every answer before the farmer sees it.**

## Architecture

```mermaid
flowchart LR
  F[Farmer app<br/>React] --> API
  A[Agronomist console<br/>React] --> API
  subgraph Backend [Python backend]
    API[FastAPI<br/>review gate, rate limits] --> AG[LangGraph agent]
    AG --> KB[(Chroma<br/>knowledge base)]
    AG --> WS[Web search agent<br/>allow-listed domains]
    AG --> LLM{{LLM: Ollama or OpenAI}}
    API --> DB[(SQLite<br/>messages, reviews)]
  end
```

## API

| Method and path | Who | Purpose |
| --- | --- | --- |
| `POST /api/conversations` | Farmer | Start a chat (name, crop) |
| `POST /api/conversations/{id}/messages` | Farmer | Ask a question; the AI draft goes to review |
| `GET /api/conversations/{id}/messages` | Farmer | Own messages and approved replies only |
| `GET /api/reviews` | Agronomist | Pending drafts, chemical advice first |
| `POST /api/reviews/{id}/approve` | Agronomist | Edit and send the reply |
| `POST /api/reviews/{id}/reject` | Agronomist | Discard a draft |
| `POST /api/kb/ingest` | Agronomist | Re-index `kb_docs/` |

Reviewer calls need the `X-Reviewer-Key` header. Interactive docs are at `/docs` when the backend runs.

- **Backend:** Python, FastAPI, LangChain, LangGraph, Chroma (vector database), SQLite
- **Front end:** React (Vite)
- **Models:** `ollama` for local, `openai` for cloud, `fake` for offline demos and tests. One setting switches them.
- **RAG first, agentic web search second:** the agent searches the knowledge base. If RAG fails, it searches the web.

This is a prototype of the design in the SRS. It is not production ready (see [Limits](#limits)).

## How the agent works

```
classify -> retrieve -> grade --ok--> draft -> review queue
                           \--fail--> web search --found--> draft -> review queue
                                           \--nothing trusted--> escalate to an agronomist
```

RAG counts as failed when no chunk scores above `MIN_SIMILARITY`, or when a model relevance check rejects the best chunk.

The web-search agent rewrites the question into a query, searches (DuckDuckGo, or Tavily if you set a key), keeps **only allow-listed domains** (default: `gov.au`, `edu.au`, `csiro.au`, `fao.org`, and a few others), reads each page, asks the model whether it helps, and tries up to 3 rounds or 15 seconds. It refuses private and local addresses (SSRF guard). If it finds nothing trusted, the question goes to an agronomist with no draft.

Safety rules in the code:
- A draft is saved as `draft`. The farmer's API returns only approved replies, so an unreviewed AI answer cannot reach them.
- Questions or drafts that mention chemicals or application rates are flagged high risk, shown first in the queue, and get a label reminder (check the current label or APVMA permit).
- The reviewer endpoints need a key. Messages are limited to 2,000 characters and 30 per hour per conversation.

## Run it (no internet or API key needed)

Backend (Python 3.12 or newer):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # PROVIDER=fake by default
uvicorn app.asgi:app --reload   # http://localhost:8000/docs
```

Front end (Node 20 or newer), in a second terminal:

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

Open the **Farmer chat** tab and ask: "My tomato leaves have brown spots with rings and a yellow halo". Then open the **Agronomist console** (reviewer key: `dev-reviewer`), edit the draft and approve it. The reply appears in the farmer's chat.

Or with Docker: `docker compose up --build`, then open http://localhost:8080.

## Use real models

**Local (Ollama):**
```bash
ollama pull llama3.1:8b
ollama pull nomic-embed-text
# in backend/.env
PROVIDER=ollama
```

**Cloud (OpenAI):**
```bash
# in backend/.env
PROVIDER=openai
OPENAI_API_KEY=sk-...
```

Each provider uses its own Chroma collection, because embeddings from different models are not compatible. Re-index after adding documents: `POST /api/kb/ingest` with the `X-Reviewer-Key` header.

With `PROVIDER=fake` the answers are placeholder text built from the retrieved source, and retrieval uses simple word-hash vectors. This is only to show the flow offline.

## Knowledge base

Put Markdown files in `backend/kb_docs/`. Add optional front matter:

```
---
title: Tomato early blight
crop: tomato
region: Australia
---
```

The four sample documents are **placeholder content written for this prototype**. Replace them with vetted extension material before anyone relies on the answers.

## Tests

```bash
cd backend && PROVIDER=fake python -m pytest -q   # 15 tests, offline
cd frontend && npm run build
```

The tests cover RAG retrieval, the crop filter, web fallback on allow-listed domains, escalation, chemical flagging, the SSRF guard, the review gate, reviewer authentication and input limits. They use a fake search provider, so they never touch the internet.

## Limits

This prototype leaves out what the SRS requires for production:

- Authentication is a shared reviewer key and the farmer chat has no login. Production needs SSO, MFA and per-user access control.
- SQLite and Chroma on local disk. Production uses Postgres with pgvector.
- No tenants, photo uploads, notifications, audit log, retention schedule or breach response.
- The live web search path (DuckDuckGo or Tavily) and the Ollama and OpenAI providers need internet or local models and were not run in the automated tests.
- No Australian privacy controls beyond the design: see SRS sections 6 and 11 (APPs, data residency, Notifiable Data Breaches, accessibility).

## Layout

```
backend/app/     agent.py (LangGraph), kb.py (Chroma), websearch.py, llm.py, risk.py, db.py, main.py (API)
backend/tests/   pytest suite
backend/kb_docs/ sample knowledge base
frontend/src/    FarmerChat.jsx, ReviewConsole.jsx
```
