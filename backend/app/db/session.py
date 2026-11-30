"""Database engine and per-request sessions.

- The *engine* holds a pool of connections to PostgreSQL. It's created once.
- A *Session* is a short-lived unit of work. Each HTTP request gets its own session via
  the `get_db` dependency, and it's closed when the request ends.

We use synchronous SQLAlchemy: it's easier to read and debug, and FastAPI runs sync
endpoints in a thread pool, so they don't block each other.
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,  # quietly replace connections that the DB closed
        connect_args={"connect_timeout": 5},
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: yields a session, rolls back on error, always closes it."""
    db = get_sessionmaker()()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
