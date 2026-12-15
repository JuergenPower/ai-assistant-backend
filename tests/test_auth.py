import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app
from settings import SettingsConfigurationError
from test_support import ConfiguredTestCase, clear_application_caches


class AccessTokenValidationTests(ConfiguredTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = TestClient(app)

    def test_valid_token_is_accepted_without_loading_agent_provider(self) -> None:
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": "test-token"}):
            with patch("main.get_agent_provider") as get_agent_provider:
                response = self.client.get(
                    "/api/auth/validate",
                    headers={"Authorization": "Bearer test-token"},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"valid": True})
        get_agent_provider.assert_not_called()

    def test_invalid_token_is_rejected(self) -> None:
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": "expected-token"}):
            response = self.client.get(
                "/api/auth/validate",
                headers={"Authorization": "Bearer wrong-token"},
            )

        self.assertEqual(response.status_code, 401)

    def test_missing_token_is_rejected(self) -> None:
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": "expected-token"}):
            response = self.client.get("/api/auth/validate")

        self.assertEqual(response.status_code, 401)

    def test_usage_endpoint_requires_access_token(self) -> None:
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": "expected-token"}):
            with patch("main.get_usage_service") as get_usage_service:
                response = self.client.get("/api/usage")

        self.assertEqual(response.status_code, 401)
        get_usage_service.assert_not_called()

    def test_missing_server_token_configuration_prevents_startup(self) -> None:
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": ""}):
            clear_application_caches()
            with self.assertRaisesRegex(
                SettingsConfigurationError,
                "BACKEND_ACCESS_TOKEN",
            ):
                with TestClient(app):
                    pass


if __name__ == "__main__":
    unittest.main()
