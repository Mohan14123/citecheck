"""
Database session management for Legislative Intelligence Platform.

Provides:
  - SQLAlchemy engine bound to DATABASE_URL
  - SessionLocal factory for creating scoped sessions
  - get_db() FastAPI dependency for request-scoped sessions
  - Base declarative class shared across all ORM models
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from typing import Generator

from backend.app.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.DATABASE_URL,
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,  # Verify connection health before checkout
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a database session.

    Yields a session that is automatically closed after the request.
    Usage in FastAPI endpoint:
        @app.get("/example")
        def example(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
