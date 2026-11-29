"""SQLite engine and session factory for Nectar AI (file: backend/nectar.db)."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BACKEND_DIR / "nectar.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"


def make_engine(url: str = DATABASE_URL) -> Engine:
    """Build an engine. Tests pass their own URL so they never touch nectar.db."""
    return create_engine(url, connect_args={"check_same_thread": False})


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db(bind: Engine | None = None) -> None:
    """Create all tables if they do not exist."""
    from app.db.models import Base

    Base.metadata.create_all(bind or engine)


@contextmanager
def get_session() -> Iterator[Session]:
    """Commit on success, roll back on error."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
