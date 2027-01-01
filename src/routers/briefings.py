from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.sessions import AuthenticatedSession, get_authenticated_session
from auth.sessions import require_csrf_token
from database.connection import get_db_session
from database.models import Preferences


router = APIRouter(prefix="/api/briefings", tags=["briefings"])


class PreferencesRequest(BaseModel):
    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, content: str) -> str:
        if not content.strip():
            raise ValueError("Preference content must not be blank.")
        return content


class PreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content: str


@router.post(
    "/preferences",
    response_model=PreferencesResponse,
    status_code=201,
    dependencies=[Depends(require_csrf_token)],
)
def set_current_preferences(
    request: PreferencesRequest,
    authenticated: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db_session),
) -> PreferencesResponse:
    preferences = Preferences(
        user_id=authenticated.user.id,
        content=request.content,
    )
    db.add(preferences)
    db.flush()

    authenticated.user.current_preferences_id = preferences.id
    db.commit()
    db.refresh(preferences)

    return PreferencesResponse.model_validate(preferences)


@router.get(
    "/preferences",
    response_model=PreferencesResponse,
)
def get_current_preferences(
    authenticated: AuthenticatedSession = Depends(get_authenticated_session),
    db: Session = Depends(get_db_session),
) -> PreferencesResponse:
    preferences_id = authenticated.user.current_preferences_id
    if preferences_id is None:
        raise HTTPException(status_code=404, detail="Current preferences not found.")

    preferences = db.scalar(
        select(Preferences).where(
            Preferences.id == preferences_id,
            Preferences.user_id == authenticated.user.id,
        )
    )
    if preferences is None:
        raise HTTPException(status_code=404, detail="Current preferences not found.")

    return PreferencesResponse.model_validate(preferences)
