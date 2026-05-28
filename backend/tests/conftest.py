import asyncio
import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"

from app.config import get_settings

get_settings.cache_clear()

from app.auth.dependencies import create_access_token
from app.database import Base, get_db
from app.main import app as fastapi_app
from app.models.models import User, Wedding, WeddingMember, WeddingRole


@pytest.fixture(scope="session")
def engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    yield engine
    asyncio.run(engine.dispose())


@pytest.fixture(scope="session")
def session_factory(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def database_setup(engine):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db(database_setup, session_factory):
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def user(db: AsyncSession):
    user = User(
        name="Test User",
        email="test.user@example.com",
        auth_provider="test",
        auth_id="test-user-1",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture
async def wedding(db: AsyncSession, user: User):
    wedding = Wedding(
        couple_name_1="Jamie",
        couple_name_2="Taylor",
        date=date.today() + timedelta(days=180),
        location="Garden Venue",
        currency="USD",
        total_budget=Decimal("20000.00"),
    )
    db.add(wedding)
    await db.flush()
    db.add(
        WeddingMember(
            user_id=user.id,
            wedding_id=wedding.id,
            role=WeddingRole.owner,
        )
    )
    await db.commit()
    await db.refresh(wedding)
    return wedding


@pytest.fixture
def test_app(database_setup, session_factory):
    async def _get_test_db():
        async with session_factory() as session:
            yield session

    fastapi_app.dependency_overrides[get_db] = _get_test_db
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def client(test_app, session_factory):
    async def _create_user_id() -> int:
        async with session_factory() as session:
            user = User(
                name="Client User",
                email="client.user@example.com",
                auth_provider="test",
                auth_id="client-user-1",
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
            return user.id

    user_id = asyncio.run(_create_user_id())
    token = create_access_token({"sub": str(user_id)})
    with TestClient(test_app) as test_client:
        test_client.headers.update({"Authorization": "Bearer " + token})
        yield test_client


@pytest_asyncio.fixture
async def async_client_noauth(test_app):
    async with AsyncClient(
        transport=ASGITransport(app=test_app),
        base_url="http://testserver",
    ) as client:
        yield client
