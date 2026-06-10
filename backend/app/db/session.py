from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy import event as sa_event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_DB_DIR = Path("cache")
_DB_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = f"sqlite+aiosqlite:///{_DB_DIR / 'icc_jobs.db'}"

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    # 30-second busy-wait so concurrent sessions don't immediately fail with SQLITE_BUSY
    connect_args={"check_same_thread": False, "timeout": 30},
)

# Enable WAL mode: allows readers and one writer to coexist without blocking each other
@sa_event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, _record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields a session and closes it after the request."""
    async with AsyncSessionLocal() as session:
        yield session
