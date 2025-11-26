"""
Pytest configuration and fixtures for testing.
"""
import pytest
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base
from app.db import AsyncSessionLocal


# Test database URL (in-memory SQLite)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="function")
async def db_session():
    """Create a test database session."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session_maker() as session:
        yield session
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest.fixture(scope="function")
def test_client(db_session):
    """Create a test FastAPI client."""
    import asyncio
    from fastapi.testclient import TestClient
    from app.main import app, get_db
    
    # Ensure db_session is ready (it's async, but we need to use it synchronously)
    # Override the database dependency
    async def override_get_db():
        # db_session is already an async session, just yield it
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    with TestClient(app) as client:
        yield client
    
    app.dependency_overrides.clear()


@pytest.fixture
def sample_products():
    """Sample products for testing."""
    return [
        {"sku": "W-001", "name": "Widget Small", "upc": "0001111111111"},
        {"sku": "W-002", "name": "Widget Large", "upc": "0002222222222"},
        {"sku": "G-010", "name": "Gadget Pro", "upc": "0003333333333"},
    ]


@pytest.fixture
async def populated_db(db_session, sample_products):
    """Database with sample products."""
    from app.models import Product
    
    for product_data in sample_products:
        product = Product(**product_data)
        db_session.add(product)
    
    await db_session.commit()
    return db_session

