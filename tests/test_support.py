import os
import unittest
from unittest.mock import patch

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
    "BACKEND_ACCESS_TOKEN": "test-backend-token",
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
