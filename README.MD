# MailMind — AI Email Agent Platform

A production-ready multi-agent AI email automation system built with **FastAPI**, **LangGraph**, **Celery**, **PostgreSQL**, and **Redis**.

---

## Architecture Overview

```
Gmail API
    │
    ▼
FastAPI Server  ──→  Redis (task queue)
    │                        │
    │                        ▼
    │              Celery Workers (4 concurrent)
    │                        │
    │               LangGraph Pipeline:
    │                 router_node
    │                     │
    │          ┌──────────┼──────────┐
    │          ▼          ▼          ▼
    │      task_agent  meeting   summary
    │          └──────────┼──────────┘
    │                     ▼
    │              validation_node
    │                     ▼
    │               db_save_node
    │                     │
    ▼                     ▼
Dashboard UI         PostgreSQL
```

---

## Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Redis 7+
- A Google Cloud project with Gmail API enabled
- An OpenAI API key (GPT-4o-mini)

---

## Local Setup (Without Docker)

### 1. Clone and install

```bash
git clone <repo>
cd email-agent-platform
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:
- `OPENAI_API_KEY` — your OpenAI key
- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` — from Google Cloud Console
- `DATABASE_URL` — your PostgreSQL connection string
- `APP_SECRET_KEY` — random 32+ char string

### 3. Start PostgreSQL and Redis

```bash
# Using Homebrew (macOS)
brew services start postgresql
brew services start redis

# Or with Docker:
docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=password postgres:16
docker run -d -p 6379:6379 redis:7
```

### 4. Start the API server

```bash
uvicorn main:app --reload --port 8000
```

Tables are created automatically on first start.

### 5. Start the Celery worker

```bash
celery -A app.workers.celery_app worker --loglevel=info --concurrency=4
```

### 6. Start Celery Beat (optional — for automatic polling)

```bash
celery -A app.workers.celery_app beat --loglevel=info
```

### 7. Open the dashboard

Visit: **http://localhost:8000**

---

## Google OAuth Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a project → Enable **Gmail API** and **Google Calendar API**
3. Go to **APIs & Services → Credentials → Create OAuth 2.0 Client**
4. Set **Authorized redirect URIs**: `http://localhost:8000/auth/google/callback`
5. Copy **Client ID** and **Client Secret** into `.env`

---

## Authenticating

1. Visit `http://localhost:8000/auth/google`
2. Grant Gmail permissions
3. You'll be redirected back with an `access_token`
4. Paste the token in the dashboard login screen

---

## Docker Compose (Recommended)

```bash
cp .env.example .env
# Edit .env with your API keys

docker compose up --build
```

Services:
| Service | Port | Description |
|---------|------|-------------|
| API     | 8000 | FastAPI server + dashboard UI |
| Worker  | —    | Celery email processing workers |
| Beat    | —    | Celery periodic email polling |
| Flower  | 5555 | Celery task monitoring |
| Postgres| 5432 | PostgreSQL database |
| Redis   | 6379 | Message broker + cache |

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/auth/google` | Start OAuth flow |
| GET | `/auth/google/callback` | OAuth callback |
| POST | `/auth/google` | Exchange code for token (JSON) |
| POST | `/process-emails` | Fetch + queue emails for processing |
| GET | `/tasks` | Get extracted tasks |
| GET | `/summaries` | Get AI summaries |
| GET | `/meetings` | Get detected meetings |
| GET | `/dashboard` | Get all dashboard data |
| GET | `/api/docs` | Swagger UI |

---

## Deployment

### Render

1. Create a new **Web Service** connected to your repo
2. Set **Build Command**: `pip install -r requirements.txt`
3. Set **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Add all environment variables from `.env.example`
5. Create a **Redis** add-on and a **PostgreSQL** add-on
6. Create separate **Background Workers** for:
   - Celery: `celery -A app.workers.celery_app worker --loglevel=info`
   - Beat: `celery -A app.workers.celery_app beat --loglevel=info`

### Railway

```bash
# Install Railway CLI
npm install -g @railway/cli
railway login
railway init
railway add postgresql redis
railway up
```

Set all env vars in the Railway dashboard under **Variables**.

Create two additional services from the same repo with different start commands for the worker and beat.

---

## Project Structure

```
email-agent-platform/
├── app/
│   ├── agents/
│   │   ├── state.py           # Shared LangGraph state (TypedDict)
│   │   ├── graph.py           # LangGraph graph assembly
│   │   ├── router_agent.py    # Email classification router
│   │   ├── task_agent.py      # Task extraction agent
│   │   ├── meeting_agent.py   # Meeting detection agent
│   │   ├── summary_agent.py   # Email summary + priority agent
│   │   ├── validation_node.py # Data validation node
│   │   ├── db_save_node.py    # Database persistence node
│   │   └── llm.py             # LLM factory + retry logic
│   ├── api/
│   │   ├── auth.py            # Google OAuth endpoints
│   │   ├── emails.py          # Email/task/meeting/dashboard endpoints
│   │   ├── schemas.py         # Pydantic request/response models
│   │   └── dependencies.py    # JWT auth dependency
│   ├── db/
│   │   ├── models.py          # SQLAlchemy ORM models
│   │   └── database.py        # Async + sync engine/sessions
│   ├── services/
│   │   ├── gmail_service.py   # Gmail API wrapper
│   │   └── email_service.py   # Email ingestion service
│   ├── workers/
│   │   ├── celery_app.py      # Celery configuration
│   │   └── tasks.py           # Celery task definitions
│   ├── config.py              # Pydantic settings
│   └── logging_config.py     # Structlog configuration
├── ui/
│   └── index.html             # Dashboard SPA
├── main.py                    # FastAPI entry point
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

---

## Key Design Decisions

**Multi-tenancy**: Every database record includes `user_id`. All queries are scoped per user.

**Idempotency**: `gmail_message_id` uniqueness per user prevents duplicate processing even if emails are fetched twice.

**Async API + Sync Workers**: FastAPI uses async SQLAlchemy for high throughput; Celery workers use synchronous SQLAlchemy since Celery runs in standard threads.

**LangGraph fan-out**: When route is `"all"`, three agents execute in parallel before fanning back in to the validation node.

**Retry logic**: LLM calls use `tenacity` (3 retries, exponential backoff). Gmail API calls do the same. Celery tasks auto-retry on failure.

**Structured logging**: All components use `structlog` with JSON output in production and pretty-printed output in development.