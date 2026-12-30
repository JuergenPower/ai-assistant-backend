from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth.sessions import hash_password, normalize_username
from database.connection import get_engine
from database.models import User


class UserProvisioningError(Exception):
    pass


def create_provisioned_user(
    db: Session,
    username: str,
    password: str,
    *,
    is_admin: bool,
) -> None:
    normalized_username = normalize_username(username)
    if not normalized_username or len(normalized_username) > 100:
        raise UserProvisioningError(
            "Username must contain between 1 and 100 characters."
        )
    if not 8 <= len(password) <= 32:
        raise UserProvisioningError(
            "Password must contain between 8 and 32 characters."
        )
    if db.scalar(
        select(User.id).where(User.username == normalized_username)
    ) is not None:
        raise UserProvisioningError("A user with that username already exists.")

    db.add(
        User(
            username=normalized_username,
            password_hash=hash_password(password),
            is_admin=is_admin,
        )
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise UserProvisioningError(
            "Could not create the user; the username may already exist."
        ) from error


def prompt_and_create_user(*, is_admin: bool) -> None:
    role = "Admin" if is_admin else "User"
    username = input(f"{role} username: ")
    password = getpass(f"{role} password (8-32 characters): ")

    try:
        with Session(get_engine()) as db:
            create_provisioned_user(
                db,
                username,
                password,
                is_admin=is_admin,
            )
    except UserProvisioningError as error:
        raise SystemExit(str(error)) from error

    print(f"Created {role.lower()} '{normalize_username(username)}'.")
