# Deployment & Development Setup

CakeMate supports two modes: **production deployment** via Docker Compose with SSL, and **local development** with hot reload and no certificates.

---

## Architecture Overview

```
Production:
┌─────────────────────────────────────────────────────────┐
│  Docker Compose                                         │
│                                                         │
│  ┌──────────┐    ┌──────────┐    ┌──────────────────┐  │
│  │  Nginx   │───►│ Next.js  │    │  FastAPI + MCP   │  │
│  │  (SSL)   │───►│ :3000    │    │  :8000           │  │
│  │  :443    │    └──────────┘    └────────┬─────────┘  │
│  └──────────┘                            │             │
│       │          ┌───────────────────────┘             │
│       │          ▼                                      │
│       │    ┌──────────┐                                │
│       │    │ Postgres │  ← volume: pgdata              │
│       │    │ :5432    │                                 │
│       │    └──────────┘                                │
│       │                                                 │
│       │    ┌──────────┐                                │
│       └───►│ Certbot  │  ← volume: certs, www          │
│            └──────────┘                                │
└─────────────────────────────────────────────────────────┘

Local Dev:
  Next.js (:3000, hot reload)
  FastAPI + MCP (:8000, hot reload via uvicorn --reload)
  Postgres (:5432, via docker-compose or local install)
  No SSL, no Nginx
```

---

## Production: Docker Compose

### Services

| Service | Image | Ports | Purpose |
|---------|-------|-------|---------|
| **nginx** | `nginx:alpine` | 80, 443 | Reverse proxy + SSL termination |
| **certbot** | `certbot/certbot` | — | Auto-renewing Let's Encrypt certs |
| **dashboard** | Custom Dockerfile (Next.js) | 3000 (internal) | Frontend app |
| **api** | Custom Dockerfile (FastAPI + MCP) | 8000 (internal) | Backend: REST API + MCP server |
| **db** | `postgres:16-alpine` | 5432 (internal) | PostgreSQL database |

### Nginx Configuration

Nginx handles:
- **SSL termination** with Let's Encrypt certificates
- **Reverse proxy** routing:
  - `/` → `dashboard:3000` (Next.js)
  - `/api/` → `api:8000` (FastAPI)
  - `/mcp/` → `api:8000` (MCP server)
- **HTTP → HTTPS redirect**
- **ACME challenge** passthrough for Certbot renewals

```nginx
# nginx/nginx.conf (simplified)
server {
    listen 80;
    server_name ${DOMAIN};

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }

    location / {
        return 301 https://$host$request_uri;
    }
}

server {
    listen 443 ssl;
    server_name ${DOMAIN};

    ssl_certificate /etc/letsencrypt/live/${DOMAIN}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${DOMAIN}/privkey.pem;

    location / {
        proxy_pass http://dashboard:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /mcp/ {
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # SSE support for MCP streaming
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
    }
}
```

### Certbot Auto-Renewal

Initial certificate acquisition:
```bash
# First run: get initial cert (nginx starts with HTTP-only config)
docker compose run --rm certbot certonly \
  --webroot --webroot-path=/var/www/certbot \
  -d ${DOMAIN} --email ${CERTBOT_EMAIL} --agree-tos --no-eff-email
```

Auto-renewal via a cron-like entrypoint or Docker restart policy:
```yaml
certbot:
  image: certbot/certbot
  volumes:
    - certs:/etc/letsencrypt
    - certbot-www:/var/www/certbot
  entrypoint: "/bin/sh -c 'trap exit TERM; while :; do certbot renew; sleep 12h & wait $${!}; done'"
```

Nginx reloads certs without downtime:
```yaml
nginx:
  command: "/bin/sh -c 'while :; do sleep 6h & wait $${!}; nginx -s reload; done & nginx -g \"daemon off;\"'"
```

### Volumes

```yaml
volumes:
  pgdata:          # PostgreSQL data — persists across container restarts
  certs:           # Let's Encrypt certificates
  certbot-www:     # ACME challenge files
```

### Docker Compose File Structure

```yaml
# deploy/docker-compose.yml
services:
  db:
    image: postgres:16-alpine
    restart: unless-stopped
    env_file: ../.env
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER}"]
      interval: 5s
      timeout: 5s
      retries: 5

  api:
    build:
      context: ..
      dockerfile: backend/Dockerfile
    restart: unless-stopped
    env_file: ../.env
    depends_on:
      db:
        condition: service_healthy
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}

  dashboard:
    build:
      context: ..
      dockerfile: frontend/Dockerfile
    restart: unless-stopped
    env_file: ../.env
    depends_on:
      - api
    environment:
      NEXT_PUBLIC_API_URL: https://${DOMAIN}/api
      NEXTAUTH_URL: https://${DOMAIN}

  nginx:
    image: nginx:alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - certs:/etc/letsencrypt:ro
      - certbot-www:/var/www/certbot:ro
    depends_on:
      - dashboard
      - api
    command: "/bin/sh -c 'while :; do sleep 6h & wait $${!}; nginx -s reload; done & nginx -g \"daemon off;\"'"

  certbot:
    image: certbot/certbot
    volumes:
      - certs:/etc/letsencrypt
      - certbot-www:/var/www/certbot
    entrypoint: "/bin/sh -c 'trap exit TERM; while :; do certbot renew; sleep 12h & wait $${!}; done'"

volumes:
  pgdata:
  certs:
  certbot-www:
```

---

## Environment Variables (.env)

All secrets and configuration live in a single `.env` file at the project root. This file is **never committed** (listed in `.gitignore`). A template is provided at `deploy/.env.example`.

```env
# === Domain ===
DOMAIN=cakemate.example.com

# === PostgreSQL ===
POSTGRES_DB=cakemate
POSTGRES_USER=cakemate
POSTGRES_PASSWORD=          # <-- set a strong password

# === Backend (FastAPI + MCP) ===
DATABASE_URL=postgresql+asyncpg://cakemate:${POSTGRES_PASSWORD}@db:5432/cakemate
SECRET_KEY=                 # <-- generate with: python -c "import secrets; print(secrets.token_urlsafe(32))"

# === Google OAuth ===
GOOGLE_CLIENT_ID=           # <-- from Google Cloud Console
GOOGLE_CLIENT_SECRET=       # <-- from Google Cloud Console

# === NextAuth (Dashboard) ===
NEXTAUTH_URL=https://${DOMAIN}
NEXTAUTH_SECRET=            # <-- generate with: openssl rand -base64 32

# === Certbot ===
CERTBOT_EMAIL=              # <-- your email for Let's Encrypt notifications
```

### .env.example

A committed `.env.example` file documents all required variables with placeholder values and comments, so new developers know what to populate.

---

## Local Development

Local dev skips Nginx/Certbot entirely. Services run directly with hot reload.

### Option A: Postgres via Docker, everything else native

```bash
# 1. Start just the database
docker compose -f deploy/docker-compose.dev.yml up -d

# 2. Run backend with hot reload
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# 3. Run frontend with hot reload
cd frontend
npm install
npm run dev   # Next.js on :3000
```

### Option B: Full local via deploy/docker-compose.dev.yml

```yaml
# deploy/docker-compose.dev.yml
services:
  db:
    image: postgres:16-alpine
    ports:
      - "5432:5432"
    environment:
      POSTGRES_DB: cakemate_dev
      POSTGRES_USER: cakemate
      POSTGRES_PASSWORD: devpassword
    volumes:
      - pgdata_dev:/var/lib/postgresql/data

  api:
    build:
      context: ..
      dockerfile: backend/Dockerfile.dev
    ports:
      - "8000:8000"
    volumes:
      - ../backend:/app          # mount source for hot reload
    environment:
      DATABASE_URL: postgresql+asyncpg://cakemate:devpassword@db:5432/cakemate_dev
      GOOGLE_CLIENT_ID: ${GOOGLE_CLIENT_ID}
      GOOGLE_CLIENT_SECRET: ${GOOGLE_CLIENT_SECRET}
      SECRET_KEY: dev-secret-not-for-production
    depends_on:
      db:
        condition: service_healthy
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  dashboard:
    build:
      context: ..
      dockerfile: frontend/Dockerfile.dev
    ports:
      - "3000:3000"
    volumes:
      - ../frontend:/app         # mount source for hot reload
      - /app/node_modules       # don't overwrite node_modules
    environment:
      NEXT_PUBLIC_API_URL: http://localhost:8000
      NEXTAUTH_URL: http://localhost:3000
      NEXTAUTH_SECRET: dev-secret-not-for-production
      GOOGLE_CLIENT_ID: ${GOOGLE_CLIENT_ID}
      GOOGLE_CLIENT_SECRET: ${GOOGLE_CLIENT_SECRET}
    depends_on:
      - api
    command: npm run dev

volumes:
  pgdata_dev:
```

### Key differences from production

| Aspect | Production | Local Dev |
|--------|-----------|-----------|
| SSL | Nginx + Certbot (auto-renewing) | None (HTTP only) |
| Proxy | Nginx reverse proxy | Direct access to ports |
| Hot reload | No (built images) | Yes (mounted source volumes or native processes) |
| Database | Internal network only | Exposed on localhost:5432 |
| Secrets | Strong `.env` values | Hardcoded dev defaults |
| Domain | `DOMAIN` variable | `localhost` |

### Running Alembic Migrations (both environments)

```bash
# From backend directory (or via docker exec for containerized)
alembic upgrade head
```

---

## Dockerfiles

### Backend (Production)

```dockerfile
# backend/Dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Backend (Dev — with reload)

```dockerfile
# backend/Dockerfile.dev
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Source is mounted as a volume — no COPY needed
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

### Frontend (Production)

```dockerfile
# frontend/Dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public

EXPOSE 3000
CMD ["node", "server.js"]
```

### Frontend (Dev — with hot reload)

```dockerfile
# frontend/Dockerfile.dev
FROM node:20-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install
# Source is mounted as a volume — no COPY needed
EXPOSE 3000
CMD ["npm", "run", "dev"]
```

---

## Project Directory Structure

```
CakeMate/
├── docs/                    # Design documentation
├── backend/
│   ├── Dockerfile
│   ├── Dockerfile.dev
│   ├── requirements.txt
│   ├── alembic/             # Database migrations
│   ├── alembic.ini
│   └── app/
│       ├── main.py          # FastAPI + MCP server entrypoint
│       ├── config.py        # Settings from env vars
│       ├── models/          # SQLAlchemy models
│       ├── services/        # Domain service layer
│       ├── api/             # FastAPI route handlers
│       ├── mcp/             # MCP tool handlers (thin adapters)
│       └── auth/            # OAuth logic
├── frontend/
│   ├── Dockerfile
│   ├── Dockerfile.dev
│   ├── package.json
│   ├── next.config.js
│   └── src/
│       ├── app/             # Next.js App Router pages
│       ├── components/      # React components
│       └── lib/             # API client, auth, utilities
├── deploy/
│   ├── docker-compose.yml   # Production deployment
│   ├── docker-compose.dev.yml # Local development
│   ├── .env.example         # Template for environment variables
│   └── nginx/
│       └── nginx.conf       # Nginx reverse proxy config
├── .env                     # Actual secrets (never committed)
└── .gitignore
```

---

## First-Time Production Setup

```bash
# 1. Clone the repo
git clone <repo-url> && cd CakeMate

# 2. Copy and populate env
cp deploy/.env.example .env
# Edit .env with your domain, secrets, Google OAuth credentials

# 3. Get initial SSL certificate
docker compose -f deploy/docker-compose.yml up -d nginx   # start with HTTP-only initially
docker compose -f deploy/docker-compose.yml run --rm certbot certonly \
  --webroot --webroot-path=/var/www/certbot \
  -d ${DOMAIN} --email ${CERTBOT_EMAIL} --agree-tos --no-eff-email

# 4. Start all services
docker compose -f deploy/docker-compose.yml up -d

# 5. Run database migrations
docker compose -f deploy/docker-compose.yml exec api alembic upgrade head
```

---

## Google OAuth Setup

Both the dashboard and MCP server authenticate users via Google OAuth. The user's Google email is stored in the `user` table and used as their identity.

### Google Cloud Console Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → Credentials
2. Create an OAuth 2.0 Client ID (Web application)
3. Set authorized redirect URIs:
   - Production: `https://${DOMAIN}/api/auth/callback/google` (NextAuth)
   - Local dev: `http://localhost:3000/api/auth/callback/google`
   - MCP OAuth callback: `https://${DOMAIN}/mcp/auth/callback` (for ChatGPT)
4. Copy Client ID and Client Secret into `.env`

### How identity flows

```
Google OAuth → user logs in → we get:
  - email (primary identifier for user lookup/creation)
  - name, avatar_url (stored for display)
  - auth_provider = "google"
  - auth_id = Google "sub" claim (stable unique ID)

On first login → auto-create user record
On subsequent logins → look up existing user by (auth_provider, auth_id)
```

> **Note:** The user's Google email is stored in the `user.email` field and used for display and communication. The stable identity key is `(auth_provider, auth_id)`, not the email (since emails can change).
