"""CakeMate FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import engine, Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - create tables on startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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

# Import and include routers
from app.auth.routes import router as auth_router  # noqa: E402

app.include_router(auth_router, prefix="/api")


# Lazy import API routers to avoid circular imports
@app.on_event("startup")
async def include_api_routers():
    """Include API routers after app initialization."""
    pass


# Include API routers directly
try:
    from app.api.weddings import router as weddings_router
    from app.api.guests import router as guests_router
    from app.api.budget import router as budget_router
    from app.api.vendors import router as vendors_router
    from app.api.tasks import router as tasks_router
    from app.api.seating import router as seating_router

    app.include_router(weddings_router, prefix="/api")
    app.include_router(guests_router, prefix="/api")
    app.include_router(budget_router, prefix="/api")
    app.include_router(vendors_router, prefix="/api")
    app.include_router(tasks_router, prefix="/api")
    app.include_router(seating_router, prefix="/api")
except ImportError:
    # API routes not yet created
    pass


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "cakemate-api"}
