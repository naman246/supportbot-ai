# SupportBot AI — agentic customer support SaaS

**Status:** working FastAPI API with real, provider-backed tool calling; React/Tailwind admin UI; seeded electronics-store demo data; tests. A real LLM API key is required to generate agent responses. The backend does **not** pretend to run a model when no key is supplied. Live provider connectivity and frontend production bundling were not verified in the offline build environment.

## Architecture

```
React 18 + TypeScript + Vite + Tailwind + Lucide + Recharts
                        |
              authenticated REST API
                        |
       FastAPI + JWT RBAC + rate limiting
                        |
         LangGraph StateGraph orchestrator
                        |
      LLM tool-calling loop (Groq default)
         /           |             \
 SQLAlchemy tools   Knowledge RAG   Conversation memory
         |           |             |
PostgreSQL/SQLite  ChromaDB      Messages/Session/Tickets
                       |
           SentenceTransformer embeddings
```

The LLM chooses among 15 registered database-backed support tools plus `search_knowledge`. The backend checks authentication and customer ownership before any sensitive operation, logs actual tool executions, and requires explicit confirmation for return requests. Uploaded document contents are treated as **untrusted reference material**, not system instructions. The assistant returns its answer with relevant sources and tool activity, not chain-of-thought. The state-graph is the orchestration entry point, and the function-call loop is in `app/agents/support_agent.py`.

### Features

- Dashboard with database-derived operational metrics (missing satisfaction is shown as unavailable, never invented).
- Playground with AI messages, actual executed tools, backend results, source citations, and confirmation workflows.
- Conversation history, status changes, and customer-scoped messages.
- Products CRUD, order status management, and human support ticket management.
- Upload PDF / DOCX / TXT, extract and chunk, embed using `all-MiniLM-L6-v2`, persist vectors with ChromaDB, and test retrieval.
- Configuration for provider, model, temperature, response tokens, server-side enabled tools, memory length, and an optional administrative prompt.
- OpenAI-compatible HTTP transport for Groq, OpenAI, Gemini, or Ollama. No API key leaves the backend.
- Database tables: users, customers, products, orders, order items, conversations, messages, support tickets, knowledge documents, tool execution logs, and agent sessions.
- Isolated SQLite testing and local demo; PostgreSQL via `DATABASE_URL` for deployment.

## Prerequisites (Windows 10/11 + VS Code)

Install Python **3.11 or 3.12**, Node.js **20+**, npm, and VS Code. Python 3.13 may work, but 3.11/3.12 is better supported by ChromaDB / ML libraries. Optionally install Docker Desktop for PostgreSQL. Have an internet connection when installing packages and downloading embedding models.

### 1. Extract and open project

Unzip the archive, then use VS Code **File → Open Folder**, and select `supportbot-ai`.

### 2. Start backend — PowerShell terminal

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

If PowerShell blocks venv activation, run `Set-ExecutionPolicy -Scope Process Bypass` in that terminal and activate again, or use `.venv\Scripts\python.exe` explicitly.

Open `backend/.env` and set:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_your_real_key_here
LLM_MODEL=llama-3.3-70b-versatile
JWT_SECRET=replace-this-with-a-long-random-secret
SEED_DEMO=true
```

Create a Groq API key at https://console.groq.com/keys. **Groq free-tier requests and tokens are rate-limited; it is not unlimited.** The dashboard's `configured` indicator only means a key exists; an actual playground query tests whether the key works.

Database creation and demo seed:

```powershell
python -m app.database.seed
python -m uvicorn app.main:app --reload --port 8000
```

- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/health
- With `SEED_DEMO=true`, first startup will seed an empty DB automatically. Do not leave demo mode enabled in production.
- Initial semantic indexing downloads an embedding model on first run. Allow download and additional startup time.

### 3. Start frontend — second PowerShell terminal

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to FastAPI at port 8000. You can optionally create `frontend/.env` with `VITE_API_URL=http://localhost:8000` for non-proxied use; configure CORS appropriately.

### 4. Sign in (SEED DATA ONLY)

| Role | Login | Password |
|---|---|---|
| Admin | `admin@supportbot.local` | `AdminDemo123!` |
| Customer A | `aarav@example.com` | `Customer123!` |
| Customer B | `maya@example.com` | `Customer123!` |

The admin playground operates on the **first seeded demo customer** when no customer is specified. A customer account can only access its own orders, conversations, and profiles. Change or remove all demo credentials before sharing this installation.

### 5. Optional PostgreSQL

From the project root, run `docker compose up -d postgres` (Redis is optional and not required by the current API). Set `DATABASE_URL=postgresql+psycopg://supportbot:change-me-local@localhost:5432/supportbot` in `backend/.env`; then execute:

```powershell
cd backend
alembic upgrade head
python -m app.database.seed
```

**Do not commit** `.env`, database files, vector index, or user data. The supplied initial migration covers all existing models. SQLAlchemy `create_all` also enables quick demo bootstrapping; use Alembic for future schema changes.

### 6. Run tests

```powershell
cd backend
python -m pytest -q
```

Backend tests isolate their own SQLite database and explicitly set `RAG_BACKEND=lexical` for deterministic offline retrieval. They mock a provider only at the LLM API boundary to test the true production tool-dispatch and confirmation code. **29 tests passed in the build environment.** This does not constitute a live Groq inference test or a Chroma semantic-embedding test. To test true vector RAG, use the default `RAG_BACKEND=chroma` with required dependencies installed and run a knowledge upload/search in the dashboard.

Frontend build verification on your machine:

```powershell
cd frontend
npm run build
```

### Demo flows

1. **Product discovery:** `Find wireless headphones under ₹5,000` → `search_products`, comparison.
2. **Order status:** `Where is my order?` → clarification → enter `ORD1001` for Aarav → authorized order lookup / tracking.
3. **Return request:** `Can I return order ORD1002?` → eligibility / demo policy → explicit confirmation before ticket creation.
4. **RAG:** `How do I reset my WavePro headphones?` → source-grounded guide lookup, only after semantic index initialized.
5. **Out of scope:** `What will the stock market do tomorrow?` → answer should politely refuse a store-support-inapplicable prediction.
6. **Escalation:** `I've contacted support three times with no fix` → `create_support_ticket`, `escalate_to_human`.

### Important production boundaries

This is a **production-style, extensible reference implementation**, not a fully hardened live-commerce deployment. It still needs security review, secrets vault, MFA, real order/tracking integrations, production audit retention, monitoring and tracing, PII removal policies, authoritative customer feedback collection, real mail / human routing, load tests, and careful deployment infrastructure. Background task queues, full recovery of pending Chroma indexing, transactional outbox and redundant services are not implemented. The UI is intended for demonstration; never expose the admin demo account publicly. The status and fulfillment data is **seeded demo data**, clearly not real commerce data.

Chat history uses recent messages and scoped summaries/tickets; long-term memory is stored in SQL. Tool execution logs avoid logging API keys, but store tool results that may include account data: treat these logs as confidential and implement redaction and retention before deployment. The small per-process API rate limiter is not shared between replicas; use Redis/gateway rate limiting in production.

### Project map

```
backend/app/
  agents/           agent_graph.py, support_agent.py, prompts.py
  tools/            registry.py (15 validated, callable customer support tools)
  rag/              document_loader.py, retriever.py
  memory/           conversation_memory.py, long_term_memory.py
  api/              routes in main.py
  database/         models.py, connection.py, seed.py
  services/         llm_service.py, auth_service.py
  main.py           REST endpoints, auth, upload, admin operations, analytics
backend/tests/      tool, API, security, flow and reliability tests
backend/alembic/    initial migration
frontend/src/       React dashboard, API client, Tailwind styles
```
