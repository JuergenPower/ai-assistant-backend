from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session

from config.settings import load_database_url


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        load_database_url().get_secret_value(),
        pool_pre_ping=True,
    )


def get_db_session() -> Generator[Session, None, None]:
    with Session(get_engine()) as session:
        yield session
