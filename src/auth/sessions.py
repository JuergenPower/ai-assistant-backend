from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import secrets

from fastapi import Depends, Header, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from database.connection import get_db_session
from database.models import User, UserSession


SESSION_COOKIE_NAME = "applied_ai_session"
SESSION_LIFETIME = timedelta(days=7)
SESSION_LIFETIME_SECONDS = int(SESSION_LIFETIME.total_seconds())
password_hash: PasswordHash = PasswordHash.recommended()


@dataclass(frozen=True)
class AuthenticatedSession:
    user: User
    session: UserSession


def normalize_username(username: str) -> str:
    return username.strip().casefold()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    return password_hash.verify(password, stored_hash)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user_session(
    db: Session,
    user: User,
) -> tuple[str, str]:
    session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=user.id,
            session_token_hash=hash_session_token(session_token),
            csrf_token=csrf_token,
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    db.commit()
    return session_token, csrf_token


def get_authenticated_session(
    request: Request,
    db: Session = Depends(get_db_session),
) -> AuthenticatedSession:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token is None:
        raise _unauthorized()

    user_session = db.scalar(
        select(UserSession).where(
            UserSession.session_token_hash == hash_session_token(session_token)
        )
    )
    if user_session is None:
        raise _unauthorized()

    expires_at = user_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        db.delete(user_session)
        db.commit()
        raise _unauthorized()

    user = db.get(User, user_session.user_id)
    if user is None or not user.is_active:
        db.delete(user_session)
        db.commit()
        raise _unauthorized()

    return AuthenticatedSession(user=user, session=user_session)


def require_csrf_token(
    authenticated: AuthenticatedSession = Depends(get_authenticated_session),
    csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    if csrf_token is None or not secrets.compare_digest(
        csrf_token,
        authenticated.session.csrf_token,
    ):
        raise HTTPException(
            status_code=403,
            detail="Missing or invalid CSRF token.",
        )


def require_admin(
    authenticated: AuthenticatedSession = Depends(get_authenticated_session),
) -> AuthenticatedSession:
    if not authenticated.user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges are required.",
        )
    return authenticated


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid or missing session.",
    )
