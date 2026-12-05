import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import LOCAL_DB, get_settings
from app.models import Base

TEST_DB_URL = get_settings().test_database_url or LOCAL_DB.rsplit("/", 1)[0] + "/turnflow_test"

# Seguro de vida: jamás borrar tablas de una base que no sea de pruebas.
assert TEST_DB_URL.endswith("_test"), "TEST_DATABASE_URL debe terminar en _test"


@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(TEST_DB_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def session(engine):
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session