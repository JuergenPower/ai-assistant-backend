from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth.sessions import hash_password, normalize_username
from database.connection import get_engine
from database.models import User
from config.user_constraints import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
)


class UserProvisioningError(Exception):
    pass


class UserAlreadyExistsError(UserProvisioningError):
    pass


def create_provisioned_user(
    db: Session,
    username: str,
    password: str,
    *,
    is_admin: bool,
) -> User:
    normalized_username = normalize_username(username)
    if not USERNAME_MIN_LENGTH <= len(normalized_username) <= USERNAME_MAX_LENGTH:
        raise UserProvisioningError(
            "Username must contain between "
            f"{USERNAME_MIN_LENGTH} and {USERNAME_MAX_LENGTH} characters."
        )
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise UserProvisioningError(
            "Password must contain between "
            f"{PASSWORD_MIN_LENGTH} and {PASSWORD_MAX_LENGTH} characters."
        )
    if db.scalar(
        select(User.id).where(User.username == normalized_username)
    ) is not None:
        raise UserAlreadyExistsError("A user with that username already exists.")

    user = User(
        username=normalized_username,
        password_hash=hash_password(password),
        is_admin=is_admin,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise UserAlreadyExistsError(
            "Could not create the user; the username may already exist."
        ) from error
    db.refresh(user)
    return user


def prompt_and_create_user(*, is_admin: bool) -> None:
    role = "Admin" if is_admin else "User"
    username = input(f"{role} username: ")
    password = getpass(
        f"{role} password "
        f"({PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters): "
    )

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
