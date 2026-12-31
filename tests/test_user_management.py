import unittest

from fastapi.testclient import TestClient

from main import app
from test_support import ConfiguredTestCase


class UserManagementEndpointTests(ConfiguredTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = TestClient(app)
        self.admin_id = self.create_test_user(is_admin=True)
        login_response = self.client.post(
            "/api/auth/login",
            json={
                "username": "test-user",
                "password": "correct-horse-battery",
            },
        )
        self.assertEqual(login_response.status_code, 200)
        self.csrf_token = login_response.json()["csrf_token"]

    def test_admin_can_list_users_and_create_users_with_either_role(self) -> None:
        regular_user = self.client.post(
            "/api/users",
            headers={"X-CSRF-Token": self.csrf_token},
            json={
                "username": " Reader ",
                "password": "reader-password",
            },
        )
        admin_user = self.client.post(
            "/api/users",
            headers={"X-CSRF-Token": self.csrf_token},
            json={
                "username": "second-admin",
                "password": "second-admin-password",
                "is_admin": True,
            },
        )

        self.assertEqual(regular_user.status_code, 201)
        self.assertEqual(regular_user.json()["username"], "reader")
        self.assertFalse(regular_user.json()["is_admin"])
        self.assertNotIn("password", regular_user.json())
        self.assertNotIn("password_hash", regular_user.json())
        self.assertEqual(admin_user.status_code, 201)
        self.assertTrue(admin_user.json()["is_admin"])

        listed_users = self.client.get("/api/users")

        self.assertEqual(listed_users.status_code, 200)
        self.assertEqual(
            [user["username"] for user in listed_users.json()],
            ["test-user", "reader", "second-admin"],
        )

    def test_non_admin_cannot_use_user_management_endpoints(self) -> None:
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
        reader_csrf_token = login_response.json()["csrf_token"]

        list_response = reader_client.get("/api/users")
        create_response = reader_client.post(
            "/api/users",
            headers={"X-CSRF-Token": reader_csrf_token},
            json={
                "username": "another-reader",
                "password": "reader-password",
            },
        )
        delete_response = reader_client.delete(
            f"/api/users/{self.admin_id}",
            headers={"X-CSRF-Token": reader_csrf_token},
        )

        self.assertEqual(list_response.status_code, 403)
        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)

    def test_mutations_require_csrf_token(self) -> None:
        create_response = self.client.post(
            "/api/users",
            json={
                "username": "reader",
                "password": "reader-password",
            },
        )
        delete_response = self.client.delete(f"/api/users/{self.admin_id}")

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)

    def test_admin_cannot_delete_self_but_can_delete_another_user(self) -> None:
        reader_id = self.create_test_user(
            username="reader",
            password="reader-password",
        )

        self_delete = self.client.delete(
            f"/api/users/{self.admin_id}",
            headers={"X-CSRF-Token": self.csrf_token},
        )
        delete_reader = self.client.delete(
            f"/api/users/{reader_id}",
            headers={"X-CSRF-Token": self.csrf_token},
        )

        self.assertEqual(self_delete.status_code, 403)
        self.assertEqual(delete_reader.status_code, 204)
        self.assertEqual(self.client.get("/api/users").status_code, 200)
        self.assertEqual(
            [user["username"] for user in self.client.get("/api/users").json()],
            ["test-user"],
        )

    def test_duplicate_username_returns_conflict(self) -> None:
        response = self.client.post(
            "/api/users",
            headers={"X-CSRF-Token": self.csrf_token},
            json={
                "username": " TEST-USER ",
                "password": "another-password",
            },
        )

        self.assertEqual(response.status_code, 409)

    def test_unknown_user_cannot_be_deleted(self) -> None:
        response = self.client.delete(
            "/api/users/9999",
            headers={"X-CSRF-Token": self.csrf_token},
        )

        self.assertEqual(response.status_code, 404)

    def test_user_management_requires_a_session(self) -> None:
        anonymous_client = TestClient(app)

        response = anonymous_client.get("/api/users")

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
