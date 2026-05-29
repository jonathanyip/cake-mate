# 🎂 CakeMate

A wedding planning app with two complementary interfaces — **ChatGPT via MCP** for creative, conversational planning and a **Next.js dashboard** for visual administration. Both share a single domain service layer, so business logic is never duplicated.

## Architecture

```
                                ┌─────────────────────────────────────┐
                                │         Domain Services             │
                                │  (state machines, budget math,      │
                                │   seating rules, task deps)         │
                                └──────┬──────────────┬───────────────┘
                                       │              │
                          ┌────────────┘              └────────────┐
                          ▼                                        ▼
                 ┌─────────────────┐                      ┌───────────────┐
                 │  FastMCP Tools  │                      │  FastAPI REST │
                 │  (~35 tools)    │                      │  (58 endpoints│)
                 └────────┬────────┘                      └───────┬───────┘
                          │                                       │
                          │ MCP/SSE                               │ HTTPS
                          ▼                                       ▼
                 ┌─────────────────┐                      ┌───────────────┐
                 │    ChatGPT      │                      │   Next.js     │
                 │  (creative UI)  │                      │  (dashboard)  │
                 └─────────────────┘                      └───────────────┘
```

**ChatGPT** handles fuzzy, exploratory tasks — "add my cousin Sarah", "compare these two venues", "what should I do next?". The **Dashboard** handles precise admin work — toggling RSVPs, dragging guests between tables, fixing typos, viewing budget charts.

## Tech Stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js 15 + TypeScript |
| Design System | [Terracotta](docs/terracotta-design.md) — warm cream, serif headlines, terracotta accent |
| API | FastAPI (Python) |
| MCP Server | FastMCP (Python) |
| Database | PostgreSQL 16 (SQLAlchemy + Alembic) |
| Auth | Google OAuth 2.0 (NextAuth.js + ChatGPT OAuth) |
| Deployment | Docker Compose + Nginx + Certbot SSL |

## Project Structure

```
cake-mate/
├── backend/                 # FastAPI + MCP server (Python)
│   ├── app/
│   │   ├── api/             # REST route handlers
│   │   ├── mcp/             # MCP tool handlers
│   │   ├── models/          # SQLAlchemy models
│   │   └── services/        # Shared domain service layer
│   ├── tests/
│   ├── alembic/             # Database migrations
│   ├── Dockerfile
│   └── Dockerfile.dev
├── frontend/                # Next.js dashboard (TypeScript)
│   ├── src/
│   │   ├── app/             # App Router pages
│   │   ├── components/      # React components
│   │   └── lib/             # API client, auth, utilities
│   ├── Dockerfile
│   └── Dockerfile.dev
├── deploy/                  # Deployment & infrastructure
│   ├── docker-compose.yml   # Production (Nginx + SSL + Certbot)
│   ├── docker-compose.dev.yml # Local development (hot reload)
│   ├── .env.example         # Environment variable template
│   └── nginx/
│       └── nginx.conf       # Reverse proxy config
├── docs/                    # Design documentation
└── README.md
```

## Quick Start — Local Development

### Option A: Docker Compose (recommended)

```bash
# Start all services with hot reload
docker compose -f deploy/docker-compose.dev.yml up --build
```

Services start at:
- **Dashboard**: http://localhost:3000
- **API + MCP**: http://localhost:8000
- **Postgres**: localhost:5432

### Option B: Native processes (uv)

```bash
# 1. Start just the database
docker compose -f deploy/docker-compose.dev.yml up -d db

# 2. Backend (uses uv — https://docs.astral.sh/uv/)
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000

# 3. Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

## Production Deployment

```
┌─────────────────────────────────────────────────────────┐
│  Docker Compose                                         │
│                                                         │
│  ┌──────────┐    ┌──────────┐    ┌──────────────────┐  │
│  │  Nginx   │───►│ Next.js  │    │  FastAPI + MCP   │  │
│  │  :443    │───►│ :3000    │    │  :8000           │  │
│  └──────────┘    └──────────┘    └────────┬─────────┘  │
│       │                                   │             │
│       │          ┌────────────────────────┘             │
│       │          ▼                                      │
│       │    ┌──────────┐                                │
│       │    │ Postgres │  ← volume: pgdata              │
│       │    └──────────┘                                │
│       │                                                 │
│       │    ┌──────────┐                                │
│       └───►│ Certbot  │  ← auto-renewing SSL           │
│            └──────────┘                                │
└─────────────────────────────────────────────────────────┘
```

```bash
# 1. Configure environment
cp deploy/.env.example .env
# Edit .env — set DOMAIN, POSTGRES_PASSWORD, SECRET_KEY, Google OAuth creds

# 2. Get initial SSL certificate
docker compose -f deploy/docker-compose.yml up -d nginx
docker compose -f deploy/docker-compose.yml run --rm certbot certonly \
  --webroot --webroot-path=/var/www/certbot \
  -d $DOMAIN --email $CERTBOT_EMAIL --agree-tos --no-eff-email

# 3. Start all services
docker compose -f deploy/docker-compose.yml up -d

# 4. Run database migrations
docker compose -f deploy/docker-compose.yml exec api alembic upgrade head
```

Nginx routes `/` → Dashboard, `/api/` → FastAPI, `/mcp/` → MCP server (with SSE support). Certbot auto-renews certificates every 12 hours.

## Running Tests

```bash
cd backend
DATABASE_URL=sqlite+aiosqlite:///:memory: uv run pytest tests/ -v
```

## Documentation

Detailed design docs are in the [`docs/`](docs/) directory:

- [Design Overview](docs/README.md) — architecture, tech stack, design rationale
- [Deployment & Dev Setup](docs/deployment.md) — Docker Compose, Nginx/SSL, local dev
- [MCP Server Design](docs/mcp-server.md) — tool categories, `get_next_actions()`, workflow enforcement
- [Database Schema](docs/schema.md) — entities, relationships, state machines
- [Terracotta Design System](docs/terracotta-design.md) — design tokens, component rules
- [UX Design](docs/ux-design.md) — interaction patterns, dashboard pages
