from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core_config import get_settings


from app.members import context
from sqlalchemy.pool import NullPool

engine = (create_engine("postgresql+psycopg://", creator=context.connect, poolclass=NullPool, hide_parameters=True)
          if context.enabled else create_engine(get_settings().database_url, pool_pre_ping=True))
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

