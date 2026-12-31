import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.sessions import SESSION_COOKIE_NAME, hash_session_token
from main import app
from database.models import UserSession
from config.settings import SettingsConfigurationError
from test_support import ConfiguredTestCase, clear_application_caches


class CookieAuthenticationTests(ConfiguredTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = TestClient(app)
        self.create_test_user(is_admin=True)

    def login(self, password: str = "correct-horse-battery"):
        return self.client.post(
            "/api/auth/login",
            json={"username": "test-user", "password": password},
        )

    def test_login_sets_http_only_session_cookie_and_returns_csrf_token(self) -> None:
        response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "test-user")
        self.assertTrue(response.json()["csrf_token"])
        self.assertTrue(response.json()["is_admin"])
        self.assertIn("httponly", response.headers["set-cookie"].lower())
        self.assertIn("samesite=lax", response.headers["set-cookie"].lower())
        current_user = self.client.get("/api/auth/me")
        self.assertEqual(current_user.status_code, 200)
        self.assertTrue(current_user.json()["is_admin"])

    def test_regular_user_is_not_admin_in_login_and_current_user_responses(self) -> None:
        self.create_test_user(
            username="reader",
            password="reader-password",
            is_admin=False,
        )
        reader_client = TestClient(app)
        login_response = reader_client.post(
            "/api/auth/login",
            json={"username": "reader", "password": "reader-password"},
        )

        self.assertEqual(login_response.status_code, 200)
        self.assertFalse(login_response.json()["is_admin"])

        current_user = reader_client.get("/api/auth/me")

        self.assertEqual(current_user.status_code, 200)
        self.assertFalse(current_user.json()["is_admin"])

    def test_login_rejects_unknown_user_and_wrong_password(self) -> None:
        wrong_password = self.login("incorrect-password")
        unknown_user = self.client.post(
            "/api/auth/login",
            json={
                "username": "unknown",
                "password": "correct-horse-battery",
            },
        )

        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(unknown_user.status_code, 401)
        self.assertEqual(wrong_password.json(), unknown_user.json())

    def test_login_rejects_passwords_shorter_than_twelve_characters(self) -> None:
        response = self.client.post(
            "/api/auth/login",
            json={"username": "test-user", "password": "short"},
        )

        self.assertEqual(response.status_code, 422)

    def test_protected_endpoint_requires_login(self) -> None:
        with patch(
            "main.get_usage_service"
        ) as get_usage_service:
            response = self.client.get("/api/usage")

        self.assertEqual(response.status_code, 401)
        get_usage_service.assert_not_called()

    def test_state_changing_endpoint_requires_csrf_token(self) -> None:
        login_response = self.login()
        csrf_token = login_response.json()["csrf_token"]

        missing_token = self.client.post(
            "/api/responses",
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )
        invalid_token = self.client.post(
            "/api/responses",
            headers={"X-CSRF-Token": "invalid"},
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )

        self.assertTrue(csrf_token)
        self.assertEqual(missing_token.status_code, 403)
        self.assertEqual(invalid_token.status_code, 403)

    def test_logout_revokes_session_and_clears_cookie(self) -> None:
        login_response = self.login()
        csrf_token = login_response.json()["csrf_token"]
        logout_response = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": csrf_token},
        )

        self.assertEqual(logout_response.status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_expired_session_is_rejected_and_removed(self) -> None:
        self.login()
        session_token = self.client.cookies.get(SESSION_COOKIE_NAME)
        if session_token is None:
            self.fail("Login did not issue a session cookie.")

        with Session(self.test_engine) as db:
            user_session = db.scalar(
                select(UserSession).where(
                    UserSession.session_token_hash == hash_session_token(session_token)
                )
            )
            if user_session is None:
                self.fail("Login did not persist a session.")
            user_session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()

        response = self.client.get("/api/auth/me")

        self.assertEqual(response.status_code, 401)

    def test_missing_database_url_prevents_startup(self) -> None:
        with patch.dict(os.environ, {"DATABASE_URL": ""}):
            clear_application_caches()
            with self.assertRaisesRegex(
                SettingsConfigurationError,
                "DATABASE_URL",
            ):
                with TestClient(app):
                    pass


if __name__ == "__main__":
    unittest.main()
