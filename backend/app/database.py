"""Database session and engine configuration."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


_engine = None
_session_factory = None


def get_engine(url: str | None = None):
    """Create async engine."""
    global _engine
    database_url = url or get_settings().database_url
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    engine = create_async_engine(database_url, echo=False, connect_args=connect_args)
    if url is None:
        _engine = engine
    return engine


def get_session_factory(engine=None):
    """Create async session factory."""
    global _session_factory
    if engine is None:
        engine = get_engine()
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    if _session_factory is None:
        _session_factory = factory
    return factory


@property
def engine():
    """Lazy engine getter."""
    global _engine
    if _engine is None:
        _engine = get_engine()
    return _engine


@property
def async_session_factory():
    """Lazy session factory getter."""
    global _session_factory
    if _session_factory is None:
        _session_factory = get_session_factory()
    return _session_factory


async def get_db() -> AsyncSession:
    """Dependency for FastAPI to get a database session."""
    global _session_factory
    if _session_factory is None:
        _session_factory = get_session_factory()
    async with _session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
