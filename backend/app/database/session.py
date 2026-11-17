"""SQLAlchemy engine and session management.

The application connects as the least-privilege ``pactscope_app`` role
(see ``DATABASE_URL``). It never connects as a superuser. The superuser
URL exists only for local scripts and tests that set up fixtures.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine = None
_SessionFactory = None


def get_engine():  # type: ignore[no-untyped-def]
    """Return the cached engine (created from settings on first use)."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_engine(settings.database_url, pool_pre_ping=True)
    return _engine


def get_session_factory():  # type: ignore[no-untyped-def]
    """Return the cached session factory."""
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _SessionFactory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: yield a session, then close it."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
