# ParentPal API — System Architecture

ParentPal is a production-oriented FastAPI backend for an AI-first parenting support product. It connects authenticated parents to curated developmental guidance and a safety-critical SOS pathway, grounding every AI response in a controlled knowledge base rather than open-ended model knowledge.

This document describes how the system is structured, how data flows through it, and how each API surface maps to underlying services.

---

## System Overview

At a high level, ParentPal follows a classic **layered architecture**:

1. **API layer** — FastAPI routers validate requests, enforce authentication, and translate domain errors into HTTP responses.
2. **Service layer** — Business logic for auth, child profiles, guidance, RAG retrieval, and SOS orchestration.
3. **Data layer** — PostgreSQL with SQLAlchemy ORM; optional pgvector for embedding search.
4. **External AI layer** — OpenAI for chat completions and embeddings, accessed through a thin, testable wrapper.

The design prioritizes **separation of concerns**, **auditability** (every guidance and SOS interaction is persisted with token and cost metrics), and **graceful degradation** (JSONB-based vector fallback when pgvector is unavailable).

```mermaid
flowchart TB
    subgraph Client["Client (Android App)"]
        APP[ParentPal Mobile]
    end

    subgraph API["FastAPI Application"]
        AUTH[Auth Router]
        CHILD[Children Router]
        GUIDE[Guidance Router]
        RAG[RAG Router]
        SOS[SOS Router]
        HEALTH[Health Router]
    end

    subgraph Services["Service Layer"]
        AS[auth_service]
        CS[child_service]
        GS[guidance_service]
        SAF[guidance_safety]
        ES[embedding_service]
        RS[rag_service]
        SS[sos_service]
        OAI[openai_service]
    end

    subgraph Data["PostgreSQL"]
        USERS[(users)]
        CHILDREN[(child_profiles)]
        CONV[(conversations)]
        DOCS[(knowledge_documents)]
        EMB[(knowledge_embeddings)]
        SOSREQ[(sos_guidance_requests)]
    end

    subgraph External["External Services"]
        OPENAI[OpenAI API]
    end

    APP --> AUTH & CHILD & GUIDE & RAG & SOS & HEALTH
    AUTH --> AS --> USERS
    CHILD --> CS --> CHILDREN
    GUIDE --> GS --> SAF
    GS --> OAI --> OPENAI
    GS --> CONV
    RAG --> RS --> ES --> OAI
    RS --> DOCS & EMB
    SOS --> SS --> RS
    SS --> OAI
    SS --> SOSREQ
    ES --> EMB
```

---

## Core Components

### Application entry point

`app/main.py` bootstraps the FastAPI application, registers routers under `/api/v1`, configures CORS (permissive in development only), and runs a **lifespan hook** that detects embedding storage mode (native pgvector vs JSONB fallback) at startup.

### Configuration

`app/core/config.py` loads settings from environment variables and `.env` via Pydantic Settings. Sensitive values (`JWT_SECRET_KEY`, `OPENAI_API_KEY`) are never hard-coded. Database URL is computed from discrete Postgres connection parameters.

### Authentication and authorization

- Passwords are hashed with **bcrypt** (`app/core/security.py`).
- Sessions are stateless **JWT** tokens (HS256, configurable expiry).
- Protected routes depend on `get_current_user` (`app/core/deps.py`), which validates the Bearer token and loads the active user.
- **Admin routes** require `is_admin=True` on the user model, enforced by `get_current_admin_user` (JWT API) or session-based `get_admin_session_user` (HTML UI).
- Child profiles, guidance history, and SOS requests are **scoped to the authenticated user**. Cross-user access returns 404 (not 403) to avoid leaking resource existence.

### Database and migrations

- **SQLAlchemy 2.x** ORM with typed `Mapped` columns.
- **Alembic** manages migrations (users → children → conversations → knowledge base → pgvector upgrade → SOS requests → admin flag).
- Docker Compose runs `alembic upgrade head` before starting the API container.

### Knowledge base pipeline

Knowledge is not embedded in application code. It is ingested from curated JSONL datasets:

| Script | Purpose |
|--------|---------|
| `scripts/ingest_knowledge.py` | CLI wrapper around `knowledge_service.ingest_jsonl_content()` |
| `scripts/generate_embeddings.py` | Generates OpenAI embeddings and upserts into `knowledge_embeddings` |
| `scripts/promote_admin.py` | Sets `is_admin=true` on a user by email |

The **admin curator UI** (`/admin/*`) and **admin JSON API** (`/api/v1/admin/*`) provide the same ingest, embed, list, and delete operations programmatically — see [Admin curator interface](#admin-curator-interface) below.

Sample datasets live in `datasets/`:

- `child_development_sample.jsonl` — general developmental guidance
- `sos_guidance_sample.jsonl` — sensitive, curated SOS scenarios

---

## RAG Architecture

Retrieval-Augmented Generation (RAG) is the backbone of both search and SOS flows.

```mermaid
sequenceDiagram
    participant Client
    participant RAGRouter as RAG / SOS Router
    participant RAGService as rag_service
    participant Embed as embedding_service
    participant OpenAI
    participant DB as PostgreSQL

    Client->>RAGRouter: POST /rag/search or SOS request
    RAGRouter->>RAGService: search_knowledge_documents()
    RAGService->>Embed: generate_embedding(query)
    Embed->>OpenAI: embeddings.create()
    OpenAI-->>Embed: query vector
    alt pgvector enabled
        RAGService->>DB: cosine_distance SQL + HNSW index
    else JSONB fallback
        RAGService->>DB: load candidates, Python cosine similarity
    end
    DB-->>RAGService: top-K documents + scores
    RAGService-->>RAGRouter: ranked matches
```

### Embedding storage dual-mode

`app/db/types.py` defines an `EmbeddingVector` type decorator that adapts to the runtime environment:

- **Production path (pgvector):** Native `vector(1536)` column with HNSW cosine index for fast approximate nearest-neighbor search.
- **Fallback path (JSONB):** Stores embedding arrays as JSON when the pgvector extension is unavailable (e.g., PostgreSQL 16 without extension support). Search falls back to in-process cosine similarity.

Detection runs via `detect_embedding_storage()` at startup and before retrieval operations.

### Retrieval filters

RAG search supports optional filters:

- `category` — e.g., `child_development` or `sos`
- `subcategory` — e.g., `behavior`, `sleep` (SQL filter at query time)
- `safety_level` — e.g., `general`, `sensitive`, `emergency_redirect`
- `age_months` — optional; matches documents with no age range or whose `[age_min_months, age_max_months]` includes the value

Search returns a `RagSearchResult` envelope with `matches` and `metrics` (latency, storage mode, score range). The public `/rag/search` endpoint exposes these metrics in the response.

SOS retrieval always constrains `category=sos` and prefers documents matching the request's `situation_category` subcategory.

### Answer generation (`rag_generation_service`)

For admin playground and future guidance integration, `generate_rag_answer()` retrieves sources then optionally calls OpenAI to summarize **only retrieved documents**. If no matches or top score is below `RAG_ANSWER_CONFIDENCE_THRESHOLD` (default 0.50), a safe fallback message is returned without calling the LLM.

### Top-of-mind (`GET /api/v1/children/{id}/top-of-mind`)

Home-screen development snapshot for a child's current age stage. The service returns three sections:

| Section | Source | Retrieval |
|---------|--------|-----------|
| **Skills mastered** | Curated milestone documents | DB filter: `content_type=skill_mastered` + age range includes child's age |
| **Skills working on** | Curated milestone documents | DB filter: `content_type=skill_working_on` + age range |
| **Top of mind articles** | Curated article documents | RAG search scoped to `content_type=top_of_mind` |

Skills use deterministic DB lookup (not RAG). Articles use semantic retrieval from a query built from `age_months`, a stage label (`infant`, `toddler`, `preschooler`, `school_age`), and optional `development_focus_areas`. All sections filter `child_development` documents with `safety_level=general` and structured age filtering (`age_min_months` / `age_max_months`). Documents without an age range match all ages; ranged documents must include the child's age in months. Article retrieval has no LLM summarization step.

Knowledge documents carry a `content_type` field (`skill_mastered`, `skill_working_on`, `top_of_mind`) set at ingest time. Milestone data lives in `datasets/development_milestones.jsonl`.

---

## Guidance and SOS Flows

### General guidance (`POST /api/v1/guidance/ask`)

```mermaid
flowchart LR
    A[Parent question] --> B{Safety pre-check}
    B -->|Blocked| X[400 + safety message]
    B -->|Pass| C[Load child profile]
    C --> D[Build contextual prompt]
    D --> E[OpenAI JSON completion]
    E --> F[Normalize + disclaimer]
    F --> G[Persist conversation + metrics]
    G --> H[Structured response]
```

General guidance uses OpenAI directly with child context (age, preferences, focus areas). It does **not** currently inject RAG-retrieved documents — a deliberate trade-off for conversational flexibility, with safety enforced through pre-flight checks and system prompt constraints.

### SOS guidance (`POST /api/v1/sos`)

```mermaid
flowchart TD
    A[SOS request] --> B[Optional child context]
    B --> C[RAG: category=sos only]
    C --> D{Top match confidence ≥ 0.55?}
    D -->|No| E[Safe fallback response]
    D -->|Yes| F[OpenAI summarize retrieved sources only]
    E --> G[Always include emergency priority message]
    F --> G
    G --> H[Persist sos_guidance_requests + metrics]
```

SOS is **retrieval-first**: the model may only summarize curated sources. When confidence is low, the system skips the LLM entirely and returns a conservative fallback urging professional help.

---

## API Endpoints

Base URL: `/api/v1` (configurable via `API_V1_PREFIX`)

Interactive documentation: `/docs` (Swagger), `/redoc`

### Health

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/health` | None | Liveness check |
| `GET` | `/api/v1/health` | None | Versioned health check |

### Authentication

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/v1/auth/register` | None | Create account |
| `POST` | `/api/v1/auth/login` | None | JSON login → JWT |
| `POST` | `/api/v1/auth/token` | None | OAuth2 form login (Swagger) |
| `GET` | `/api/v1/auth/me` | JWT | Current user profile |

### Child profiles

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/v1/children` | JWT | Create child profile |
| `GET` | `/api/v1/children` | JWT | List user's children |
| `GET` | `/api/v1/children/{id}` | JWT | Get one profile |
| `GET` | `/api/v1/children/{id}/top-of-mind` | JWT | Three-section age-stage snapshot (skills + RAG articles) |
| `PATCH` | `/api/v1/children/{id}` | JWT | Partial update |
| `DELETE` | `/api/v1/children/{id}` | JWT | Delete profile |

### AI features

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/v1/guidance/ask` | JWT | Age-aware parenting guidance |
| `POST` | `/api/v1/rag/search` | JWT | Semantic knowledge search |
| `POST` | `/api/v1/sos` | JWT | RAG-backed SOS guidance |

### Admin curator interface

Curators manage the knowledge base through a session-protected web UI and a parallel JSON API (both require an admin account).

```mermaid
flowchart TB
    subgraph AdminUI["Admin Web UI /admin"]
        Login[login]
        Dash[dashboard]
        Docs[documents]
        Ingest[ingest]
        Play[search playground]
    end

    subgraph AdminAPI["Admin JSON API /api/v1/admin"]
        Stats[GET /stats]
        DocCRUD[documents CRUD]
        Jsonl[POST /ingest/jsonl]
        Embed[POST /embeddings/generate]
        Search[POST /rag/search]
        Answer[POST /rag/answer]
    end

    KS[knowledge_service]
    RS[rag_service]
    RG[rag_generation_service]

    Login --> Dash
    Dash & Docs & Ingest & Play --> KS
    Play --> RS & RG
    AdminAPI --> KS & RS & RG
```

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/admin/login` | None | Curator login form |
| `POST` | `/admin/login` | None | Session login (admin users only) |
| `GET` | `/admin/` | Session | Dashboard (stats) |
| `GET` | `/admin/documents` | Session | Document list + filters |
| `GET` | `/admin/ingest` | Session | Single-doc + JSONL upload forms |
| `GET` | `/admin/search` | Session | RAG search playground |
| `GET` | `/api/v1/admin/stats` | Admin JWT | Knowledge + embedding stats |
| `GET` | `/api/v1/admin/documents` | Admin JWT | Paginated document list |
| `POST` | `/api/v1/admin/documents` | Admin JWT | Create document |
| `DELETE` | `/api/v1/admin/documents/{id}` | Admin JWT | Delete document |
| `POST` | `/api/v1/admin/ingest/jsonl` | Admin JWT | Upload JSONL file |
| `POST` | `/api/v1/admin/embeddings/generate` | Admin JWT | Embed all or selected IDs |
| `POST` | `/api/v1/admin/rag/search` | Admin JWT | Extended search with metrics |
| `POST` | `/api/v1/admin/rag/answer` | Admin JWT | Retrieve + generate grounded answer |

Promote a user to admin after normal registration:

```bash
python scripts/promote_admin.py parent@example.com
```

Then open `http://localhost:8000/admin/login`.

### Representative request/response shapes

**Guidance ask**

```json
// Request
{ "child_id": 1, "question": "How can I help my toddler settle at bedtime?" }

// Response (abbreviated)
{
  "conversation_id": 42,
  "summary": "...",
  "developmental_context": "...",
  "suggested_actions": ["..."],
  "watch_out_for": ["..."],
  "when_to_seek_help": ["..."],
  "disclaimer": "...",
  "metrics": { "latency_ms": 850, "model": "gpt-4o", "total_tokens": 600, ... }
}
```

**RAG search**

```json
// Request
{ "query": "bedtime routines for toddlers", "category": "child_development", "subcategory": "sleep", "top_k": 5 }

// Response (abbreviated)
{
  "query": "...",
  "matches": [{ "document_id": 2, "title": "...", "similarity_score": 0.82, ... }],
  "metrics": { "latency_ms": 45, "storage_mode": "jsonb", "match_count": 3, ... }
}
```

**SOS**

```json
// Request
{ "child_id": 1, "situation_category": "behavior", "user_description": "Hitting at a playdate" }

// Response (abbreviated)
{
  "sos_request_id": 7,
  "emergency_priority_message": "If the child is in immediate danger, call emergency services now.",
  "retrieved_guidance_summary": "...",
  "immediate_steps": ["..."],
  "what_not_to_do": ["..."],
  "when_to_call_emergency_services": ["..."],
  "sources": [{ "document_id": 10, "similarity_score": 0.88, ... }],
  "disclaimer": "...",
  "metrics": { ... }
}
```

---

## Deployment Topology

```mermaid
flowchart LR
    subgraph DockerCompose["Docker Compose"]
        API[parentpal-api<br/>FastAPI + Uvicorn]
        DB[(parentpal-db<br/>PostgreSQL 16)]
    end

    OPENAI[OpenAI API]

    API --> DB
    API --> OPENAI
```

**Local development** typically runs PostgreSQL via Homebrew and Uvicorn with hot reload. **Containerized deployment** uses `docker-compose.yml`: the API service waits for database health, applies migrations, then serves on port 8000.

---

## Testing Strategy

The test suite (`app/tests/`, 60+ tests) uses:

- **SQLite in-memory** database for fast integration tests
- **Mocked OpenAI** completions and embeddings for deterministic AI behavior
- Coverage across auth, child CRUD, guidance safety blocks, RAG search (including subcategory + metrics), RAG answer generation, knowledge service CRUD, admin API authorization, and SOS confidence fallback

This allows CI-friendly validation without live API keys or Postgres.

---

## Technology Stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.12 |
| Web framework | FastAPI 0.115 |
| Server | Uvicorn |
| ORM | SQLAlchemy 2.x |
| Migrations | Alembic |
| Database | PostgreSQL 16+ |
| Vector search | pgvector (with JSONB fallback) |
| Validation | Pydantic v2 |
| Auth | JWT (python-jose) + bcrypt; session cookies for admin UI |
| Admin UI | Jinja2 templates + static CSS |
| AI | OpenAI GPT-4o (chat), text-embedding-3-small (embeddings) |
| Testing | pytest + httpx |

---

## Design Principles

1. **Curated over generative** — SOS and RAG paths prioritize retrieved documents over model parametric knowledge.
2. **Fail safe, not silent** — Low-confidence SOS returns explicit fallback language; missing API keys return 503, not empty responses.
3. **Observable by default** — Token counts, latency, and estimated cost are returned to the client and persisted for every AI interaction.
4. **Environment portability** — pgvector/JSONB dual-mode ensures development proceeds on standard Postgres installs without blocking on extension availability.
