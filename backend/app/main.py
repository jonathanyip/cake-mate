"""CakeMate FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - run Alembic migrations on startup."""
    import asyncio

    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config("alembic.ini")
    # Run the synchronous Alembic command in a worker thread so its internal
    # asyncio.run() isn't called from within the running event loop.
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")
    yield


app = FastAPI(
    title="CakeMate API",
    description="Wedding planner application API",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        f"https://{settings.domain}",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Auth router
from app.auth.routes import router as auth_router  # noqa: E402

app.include_router(auth_router, prefix="/api")

# API routers
from app.api.weddings import router as weddings_router  # noqa: E402
from app.api.guests import router as guests_router  # noqa: E402
from app.api.budget import router as budget_router  # noqa: E402
from app.api.vendors import router as vendors_router  # noqa: E402
from app.api.tasks import router as tasks_router  # noqa: E402
from app.api.seating import router as seating_router  # noqa: E402

app.include_router(weddings_router, prefix="/api")
app.include_router(guests_router, prefix="/api")
app.include_router(budget_router, prefix="/api")
app.include_router(vendors_router, prefix="/api")
app.include_router(tasks_router, prefix="/api")
app.include_router(seating_router, prefix="/api")

# MCP server mount
import logging

_logger = logging.getLogger(__name__)

try:
    from app.mcp.server import mcp  # noqa: E402

    mcp_app = mcp.http_app()
    app.mount("/mcp", mcp_app)
except Exception:
    _logger.exception("Failed to mount MCP server at /mcp — MCP tools will be unavailable")


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "cakemate-api"}
