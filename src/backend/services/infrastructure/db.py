"""Database session helpers."""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.backend.core.config import settings


class DatabaseSessionManager:
    """Thread-safe SQLAlchemy session manager."""

    def __init__(self):
        self._engine = None
        self._session_factory = None

    def _get_engine(self):
        if self._engine is None:
            db_url = (
                f"postgresql://{settings.POSTGRES_USER}:{settings.POSTGRES_PASSWORD}"
                f"@{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/{settings.POSTGRES_DB}"
            )
            self._engine = create_engine(db_url, echo=False, pool_pre_ping=True)
        return self._engine

    def _get_session_factory(self):
        if self._session_factory is None:
            self._session_factory = sessionmaker(bind=self._get_engine())
        return self._session_factory

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        session = self._get_session_factory()()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


db_manager = DatabaseSessionManager()


@contextmanager
def get_db_session() -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session."""
    with db_manager.get_session() as session:
        yield session


__all__ = ["DatabaseSessionManager", "db_manager", "get_db_session"]
