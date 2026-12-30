import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app
from config.settings import (
    REQUIRED_ENVIRONMENT_VARIABLES,
    SettingsConfigurationError,
    load_settings,
)
from test_support import ConfiguredTestCase, REQUIRED_TEST_ENVIRONMENT, clear_application_caches


class SettingsTests(unittest.TestCase):
    def test_missing_required_variables_are_reported_together(self) -> None:
        with self.assertRaises(SettingsConfigurationError) as context:
            load_settings({})

        for name in REQUIRED_ENVIRONMENT_VARIABLES:
            self.assertIn(name, str(context.exception))

    def test_openai_admin_key_is_optional(self) -> None:
        settings = load_settings(REQUIRED_TEST_ENVIRONMENT)

        self.assertIsNone(settings.openai_admin_key)


class SettingsStartupTests(ConfiguredTestCase):
    def test_missing_required_setting_prevents_startup(self) -> None:
        with patch.dict(os.environ, {"OPENALEX_API_KEY": ""}):
            clear_application_caches()
            with self.assertRaisesRegex(
                SettingsConfigurationError,
                "OPENALEX_API_KEY",
            ):
                with TestClient(app):
                    pass
