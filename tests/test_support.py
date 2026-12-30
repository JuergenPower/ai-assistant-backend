import os
import unittest
from collections.abc import Generator
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from auth.sessions import hash_password, normalize_username
from database.connection import Base, get_db_session
from main import app
from database.models import User
from main import (
    get_agent_provider,
    get_agent_tool_registry,
    get_openalex_client,
    get_settings,
    get_usage_service,
)


REQUIRED_TEST_ENVIRONMENT = {
    "OPENAI_API_KEY": "test-openai-key",
    "OPENAI_MODEL": "test-model",
    "TAVILY_API_KEY": "test-tavily-key",
    "OPENALEX_API_KEY": "test-openalex-key",
    "DATABASE_URL": "sqlite+pysqlite:///:memory:",
    "SESSION_COOKIE_SECURE": "false",
    "OPENAI_ADMIN_KEY": "",
}


def clear_application_caches() -> None:
    get_settings.cache_clear()
    get_openalex_client.cache_clear()
    get_agent_tool_registry.cache_clear()
    get_agent_provider.cache_clear()
    get_usage_service.cache_clear()


class ConfiguredTestCase(unittest.TestCase):
    def setUp(self) -> None:
        environment_patch = patch.dict(os.environ, REQUIRED_TEST_ENVIRONMENT)
        environment_patch.start()
        self.addCleanup(environment_patch.stop)

        clear_application_caches()
        self.addCleanup(clear_application_caches)

        self.test_engine: Engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.test_engine)

        def override_get_db_session() -> Generator[Session, None, None]:
            with Session(self.test_engine) as session:
                yield session

        app.dependency_overrides[get_db_session] = override_get_db_session
        self.addCleanup(app.dependency_overrides.pop, get_db_session, None)
        self.addCleanup(self.test_engine.dispose)

    def create_test_user(
        self,
        username: str = "test-user",
        password: str = "correct-horse-battery",
        *,
        is_admin: bool = False,
    ) -> int:
        user = User(
            username=normalize_username(username),
            password_hash=hash_password(password),
            is_admin=is_admin,
        )
        with Session(self.test_engine) as session:
            session.add(user)
            session.commit()
            return user.id
