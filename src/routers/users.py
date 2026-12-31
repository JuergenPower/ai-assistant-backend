from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.provisioning import (
    UserAlreadyExistsError,
    UserProvisioningError,
    create_provisioned_user,
)
from auth.sessions import AuthenticatedSession, require_admin, require_csrf_token
from auth.sessions import normalize_username
from database.connection import get_db_session
from database.models import User
from config.user_constraints import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
)


router = APIRouter(prefix="/api/users", tags=["users"])


class UserCreateRequest(BaseModel):
    username: str = Field(
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
    )
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )
    is_admin: bool = False

    @field_validator("username")
    @classmethod
    def normalize_username(cls, username: str) -> str:
        normalized = normalize_username(username)
        if len(normalized) < USERNAME_MIN_LENGTH:
            raise ValueError("Username must not be empty.")
        if len(normalized) > USERNAME_MAX_LENGTH:
            raise ValueError(
                f"Username must contain at most {USERNAME_MAX_LENGTH} characters."
            )
        return normalized


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_active: bool
    is_admin: bool
    created_at: datetime


@router.get("", response_model=list[UserResponse])
def list_users(
    _: AuthenticatedSession = Depends(require_admin),
    db: Session = Depends(get_db_session),
) -> list[UserResponse]:
    users = db.scalars(select(User).order_by(User.id)).all()
    return [UserResponse.model_validate(user) for user in users]


@router.post(
    "",
    response_model=UserResponse,
    status_code=201,
    dependencies=[Depends(require_csrf_token)],
)
def create_user(
    request: UserCreateRequest,
    _: AuthenticatedSession = Depends(require_admin),
    db: Session = Depends(get_db_session),
) -> UserResponse:
    try:
        user = create_provisioned_user(
            db,
            request.username,
            request.password,
            is_admin=request.is_admin,
        )
    except UserAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except UserProvisioningError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return UserResponse.model_validate(user)


@router.delete(
    "/{user_id}",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_csrf_token)],
)
def delete_user(
    user_id: int,
    authenticated: AuthenticatedSession = Depends(require_admin),
    db: Session = Depends(get_db_session),
) -> Response:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == authenticated.user.id:
        raise HTTPException(
            status_code=403,
            detail="Administrators cannot delete their own account.",
        )

    db.delete(user)
    db.commit()
    return Response(status_code=204)
