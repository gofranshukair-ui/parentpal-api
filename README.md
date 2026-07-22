# ParentPal API

Production-quality FastAPI backend for **ParentPal**, an AI-first parenting support Android app.

## Tech stack

- Python 3.12
- FastAPI
- PostgreSQL
- SQLAlchemy 2.x
- Alembic
- Pydantic v2
- JWT authentication
- bcrypt password hashing
- OpenAI (guidance, SOS, embeddings, RAG answer generation)
- pgvector with JSONB fallback for vector search
- Jinja2 admin curator UI

## Project structure

```
app/
  main.py              # FastAPI application factory
  core/
    config.py          # Environment-based settings
    security.py        # JWT + bcrypt helpers
    deps.py            # Auth + admin dependencies
  db/
    database.py        # Engine, session, dependency
    base.py            # SQLAlchemy declarative base
    types.py           # pgvector / JSONB embedding adapter
  models/              # ORM models
  schemas/             # Pydantic request/response models
  routers/             # API + admin UI route modules
  services/            # Business logic layer
  templates/admin/     # Curator web UI (Jinja2)
  static/admin/        # Admin CSS
  tests/               # Pytest suite
alembic/               # Database migrations
scripts/               # Ingest, embeddings, promote admin
datasets/              # Sample JSONL knowledge files
```

## Quick start

### 1. Prerequisites

- **Python 3.12** (required — matches Docker and `pyproject.toml`)
- **PostgreSQL** — via Docker *or* Homebrew (pick one below)
- Docker is optional; only needed if you use the Docker workflow

Install Python 3.12 with **pyenv** (recommended on macOS):

```bash
pyenv install 3.12.13
pyenv local 3.12.13   # uses .python-version in this repo
```

> **Note:** Homebrew's `python@3.12` can fail on newer macOS versions with a `pyexpat` / `libexpat` error when creating a venv. pyenv builds a working 3.12 from source.

### 2. Local setup

```bash
# Use pyenv's Python explicitly when creating the venv
~/.pyenv/versions/3.12.13/bin/python -m venv .venv
source .venv/bin/activate
python --version    # should show Python 3.12.13
pip install -r requirements.txt
cp .env.example .env
```

Set `OPENAI_API_KEY` and `JWT_SECRET_KEY` in `.env` for AI features and auth.

### 3. Start PostgreSQL

Pick **one** option.

#### Option A — Homebrew (no Docker)

```bash
brew install postgresql@16
brew services start postgresql@16

# Add psql to your PATH (Homebrew prints this after install)
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"

# Create the app database user and database
psql postgres -c "CREATE USER parentpal WITH PASSWORD 'parentpal' CREATEDB;"
psql postgres -c "CREATE DATABASE parentpal OWNER parentpal;"
```

#### Option B — Docker

Install [Docker Desktop for Mac](https://www.docker.com/products/docker-desktop/), then:

```bash
docker compose up -d db
```

### 4. Run migrations

```bash
alembic upgrade head
```

### 5. Start the API

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.

### 6. Health check

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/v1/health
```

## Knowledge base setup

Ingest sample datasets and generate embeddings:

```bash
python scripts/ingest_knowledge.py datasets/child_development_sample.jsonl
python scripts/ingest_knowledge.py datasets/sos_guidance_sample.jsonl
python scripts/generate_embeddings.py
```

Or use the **admin curator UI** after promoting an admin user (see below).

## Admin curator interface

1. Register a normal account via `POST /api/v1/auth/register` or Swagger.
2. Promote that user to admin:

```bash
python scripts/promote_admin.py parent@example.com
```

3. Open the curator UI: `http://localhost:8000/admin/login`

From the UI you can view stats, list/delete documents, ingest JSONL or single documents, generate embeddings, and run the RAG search playground (with optional answer generation).

Admin JSON API (Bearer JWT from an admin user): `/api/v1/admin/*` — see `docs/architecture.md` for full endpoint list.

## Docker (full stack)

Requires Docker Desktop.

```bash
cp .env.example .env
docker compose up --build
```

## Deploy for team testing (Render)

A [Render Blueprint](render.yaml) is included for staging/production:

1. Push this repo to GitHub and create a **Blueprint** from `render.yaml` on [Render](https://dashboard.render.com/blueprints).
2. Set `JWT_SECRET_KEY` and `OPENAI_API_KEY` on the `parentpal-api` service.
3. After deploy, seed knowledge (ingest + embeddings) against the Render database.
4. Use the service URL (e.g. `https://parentpal-api.onrender.com`) as `API_URL` in the mobile app's `eas.json`.

See the mobile app repo [`DEPLOY.md`](../mobile_app/DEPLOY.md) for the full API + EAS build workflow.

## Development

Run tests:

```bash
pytest
```

Interactive API docs:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

Architecture and API reference: `docs/architecture.md`

## What's included

- User registration, login, JWT auth
- Child profile CRUD (user-scoped)
- AI parenting guidance with safety pre-checks
- RAG semantic search with category/subcategory filters and metrics
- Top-of-mind age-stage cards (`GET /api/v1/children/{id}/top-of-mind`) for home screen
- SOS guidance (retrieval-first, confidence fallback)
- Knowledge ingest + embedding pipeline (CLI and admin UI)
- Admin curator web UI + admin JSON API (`is_admin` flag on users)

## Environment variables

See `.env.example` for all supported configuration options, including:

- `RAG_ANSWER_CONFIDENCE_THRESHOLD` — minimum top match score for generated answers (default `0.50`)
- `RAG_GENERATION_ENABLED` — toggle RAG answer generation in admin playground

## License

Proprietary — ParentPal
