import unittest

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Preferences, User
from main import app
from test_support import ConfiguredTestCase


class BriefingsPreferencesEndpointTests(ConfiguredTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = TestClient(app)
        self.user_id = self.create_test_user()
        login_response = self.client.post(
            "/api/auth/login",
            json={
                "username": "test-user",
                "password": "correct-horse-battery",
            },
        )
        self.assertEqual(login_response.status_code, 200)
        self.csrf_token = login_response.json()["csrf_token"]

    def test_current_preferences_can_be_created_and_retrieved(self) -> None:
        missing_preferences = self.client.get("/api/briefings/preferences")
        self.assertEqual(missing_preferences.status_code, 404)

        created_preferences = self.client.post(
            "/api/briefings/preferences",
            headers={"X-CSRF-Token": self.csrf_token},
            json={"content": "Research AI engineering developments."},
        )
        self.assertEqual(created_preferences.status_code, 201)
        created_data = created_preferences.json()
        self.assertEqual(
            created_data["content"],
            "Research AI engineering developments.",
        )

        current_preferences = self.client.get("/api/briefings/preferences")
        self.assertEqual(current_preferences.status_code, 200)
        self.assertEqual(current_preferences.json(), created_data)

    def test_setting_preferences_keeps_old_versions_and_updates_current_pointer(
        self,
    ) -> None:
        first_response = self.client.post(
            "/api/briefings/preferences",
            headers={"X-CSRF-Token": self.csrf_token},
            json={"content": "First preference version."},
        )
        second_response = self.client.post(
            "/api/briefings/preferences",
            headers={"X-CSRF-Token": self.csrf_token},
            json={"content": "Second preference version."},
        )

        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(second_response.status_code, 201)
        first_id = first_response.json()["id"]
        second_id = second_response.json()["id"]
        self.assertNotEqual(first_id, second_id)

        with Session(self.test_engine) as db:
            user = db.get(User, self.user_id)
            preference_ids = db.scalars(
                select(Preferences.id).where(Preferences.user_id == self.user_id)
            ).all()

        self.assertIsNotNone(user)
        self.assertEqual(user.current_preferences_id, second_id)
        self.assertCountEqual(preference_ids, [first_id, second_id])

    def test_mutations_require_csrf_and_reads_require_a_session(self) -> None:
        missing_csrf = self.client.post(
            "/api/briefings/preferences",
            json={"content": "Research AI engineering developments."},
        )
        anonymous_read = TestClient(app).get("/api/briefings/preferences")

        self.assertEqual(missing_csrf.status_code, 403)
        self.assertEqual(anonymous_read.status_code, 401)

    def test_blank_preferences_are_rejected(self) -> None:
        response = self.client.post(
            "/api/briefings/preferences",
            headers={"X-CSRF-Token": self.csrf_token},
            json={"content": "   "},
        )

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
