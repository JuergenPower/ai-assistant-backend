import unittest

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import User
from test_support import ConfiguredTestCase
from auth.provisioning import (
    UserProvisioningError,
    create_provisioned_user,
)


class UserProvisioningTests(ConfiguredTestCase):
    def test_creates_multiple_regular_users_separately_from_admin(self) -> None:
        with Session(self.test_engine) as db:
            create_provisioned_user(
                db,
                "first-reader",
                "first-reader-password",
                is_admin=False,
            )
            create_provisioned_user(
                db,
                "second-reader",
                "second-reader-password",
                is_admin=False,
            )
            create_provisioned_user(
                db,
                "initial-admin",
                "initial-admin-password",
                is_admin=True,
            )
            users = db.scalars(select(User).order_by(User.username)).all()

        self.assertEqual(
            [(user.username, user.is_admin) for user in users],
            [
                ("first-reader", False),
                ("initial-admin", True),
                ("second-reader", False),
            ],
        )

    def test_duplicate_usernames_are_rejected_case_insensitively(self) -> None:
        with Session(self.test_engine) as db:
            create_provisioned_user(
                db,
                "reader",
                "first-reader-password",
                is_admin=False,
            )

            with self.assertRaises(UserProvisioningError):
                create_provisioned_user(
                    db,
                    "READER",
                    "second-reader-password",
                    is_admin=False,
                )


if __name__ == "__main__":
    unittest.main()
