# CakeMate — Design Overview

> This is the root design document. Detailed sections live in their own files.

## What is CakeMate?

CakeMate is a wedding planning app with two complementary interfaces:

1. **ChatGPT + MCP Server (Python/FastMCP)** — The **creative interface**. Users converse with ChatGPT for brainstorming, advice, bulk natural-language data entry, comparisons, and planning guidance. The MCP server handles business logic and workflow enforcement.
2. **Dashboard (Next.js)** — The **admin interface**. Displays rich visualizations (charts, kanban, seating maps) and supports **inline editing** for quick fixes, status toggles, and corrections. Also supports paste/CSV import for bulk guest entry.

The two modes are complementary:
- **Chat** for fuzzy, creative, exploratory work ("add my cousin Sarah", "compare these venues", "what should I do next?")
- **Dashboard** for precise, repetitive admin work (fix a typo, toggle an RSVP, drag a guest to a table)

Both interfaces share the same domain service layer — business logic is never duplicated.

```
┌─────────────┐         ┌──────────────┐
│   ChatGPT   │◄───────►│  MCP Server  │
│   (User)    │   MCP   │  (FastMCP)   │
└─────────────┘         └──────┬───────┘
                               │
                    ┌──────────┴──────────┐
                    │  Domain Services    │
                    │  (shared logic)     │
                    └──────────┬──────────┘
                               │
┌──────────┐           ┌──────┴───────┐
│  Nginx   │──────────►│  PostgreSQL  │
│  (SSL)   │           └──────┬───────┘
└────┬─────┘                  │
     │                 ┌──────┴───────┐
     └────────────────►│  Dashboard   │
                       │  (Next.js)   │◄──── FastAPI (read + write API)
                       └──────────────┘
```

## Tech Stack

| Layer            | Technology                        |
| ---------------- | --------------------------------- |
| Frontend         | Next.js + TypeScript              |
| Design System    | Terracotta (typeui.sh) — warm cream, serif headlines, terracotta accent |
| Read/Write API   | FastAPI (Python)                  |
| MCP Server       | FastMCP (Python)                  |
| Database         | PostgreSQL 16                     |
| ORM              | SQLAlchemy / SQLModel             |
| Validation       | Pydantic                          |
| Auth             | OAuth 2.0 (Google) — NextAuth.js (dashboard), ChatGPT OAuth (MCP) |
| Migrations       | Alembic                           |
| Deployment       | Docker Compose + Nginx + Certbot (SSL) |
| Dev Environment  | Hot reload (uvicorn --reload, next dev) |

**Why PostgreSQL over NoSQL?**
- Wedding data is highly relational (guests → tables, vendors → budget categories, RSVPs → guests)
- Strong consistency needed for budget math, guest counts, seating assignments
- PostgreSQL JSONB columns provide schema flexibility for user-defined fields (e.g., custom guest attributes, mood board notes)

## Design Documents

| Document | Description |
| -------- | ----------- |
| [Planning Modules](./modules.md) | All 21 wedding planning modules (core + supporting) |
| [Workflows & State Machines](./workflows.md) | Domain state machines, cross-domain triggers, planning phases |
| [MCP Server Design](./mcp-server.md) | Tool categories, `get_next_actions()`, workflow enforcement |
| [UX Design](./ux-design.md) | User experience principles, two-mode interaction, dashboard design |
| [Database Schema](./schema.md) | Entities, relationships, and high-level schema |
| [Open Questions](./open-questions.md) | Unresolved design decisions |
| [Deployment & Dev Setup](./deployment.md) | Docker Compose, Nginx/SSL, local dev, project structure |
| [Terracotta Design System](./terracotta-design.md) | Design tokens: colors, typography, spacing, component rules |
| [Terracotta Skill File](./terracotta-skill.md) | AI coding assistant instructions for generating Terracotta-compliant UI |
| [UX Review](./review-ux.md) | Independent UX review from a wedding planner's perspective |
| [Technical Review](./review-technical.md) | Independent architecture review from a senior engineer |
