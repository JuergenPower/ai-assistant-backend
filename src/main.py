from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Response
from langchain_core.exceptions import ModelError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.sessions import (
    SESSION_COOKIE_NAME,
    SESSION_LIFETIME_SECONDS,
    AuthenticatedSession,
    create_user_session,
    get_authenticated_session,
    normalize_username,
    require_csrf_token,
    verify_password,
)
from agent.provider import LangChainAgentProvider
from agent.workflow import WorkflowStep
from agent.types import LLMMessage
from database.connection import get_db_session
from database.models import User
from services.openalex_client import OpenAlexClient
from services.openalex_usage_client import OpenAlexUsageClient
from services.openai_usage_client import OpenAIUsageClient
from services.tavily_usage_client import TavilyUsageClient
from services.usage_models import UsageResponse
from services.usage_service import UsageService, UsageServiceUnavailable
from config.settings import Settings, load_settings
from config.user_constraints import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    USERNAME_MAX_LENGTH,
    USERNAME_MIN_LENGTH,
)
from tools.agent_registry import AgentToolInfo, AgentToolRegistry
from routers.briefings import router as briefings_router
from routers.users import router as users_router


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class ResponsesRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)


class ResponsesResult(BaseModel):
    text: str
    workflow: list[WorkflowStep]


class TokenValidationResult(BaseModel):
    valid: bool


class LoginRequest(BaseModel):
    username: str = Field(
        min_length=USERNAME_MIN_LENGTH,
        max_length=USERNAME_MAX_LENGTH,
    )
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    )


class AuthResponse(BaseModel):
    username: str
    csrf_token: str
    is_admin: bool


class ToolsResponse(BaseModel):
    tools: list[AgentToolInfo]


@lru_cache
def get_settings() -> Settings:
    return load_settings()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    get_settings()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(briefings_router)
app.include_router(users_router)


@lru_cache
def get_openalex_client() -> OpenAlexClient:
    return OpenAlexClient(get_settings().openalex_api_key.get_secret_value())


@lru_cache
def get_agent_tool_registry() -> AgentToolRegistry:
    return AgentToolRegistry(
        get_openalex_client(),
        get_settings().tavily_api_key.get_secret_value(),
    )


@lru_cache
def get_agent_provider() -> LangChainAgentProvider:
    return LangChainAgentProvider(get_settings(), get_agent_tool_registry)


@lru_cache
def get_usage_service() -> UsageService:
    settings = get_settings()
    return UsageService(
        OpenAIUsageClient(
            settings.openai_admin_key.get_secret_value()
            if settings.openai_admin_key is not None
            else None
        ),
        TavilyUsageClient(settings.tavily_api_key.get_secret_value()),
        OpenAlexUsageClient(get_openalex_client()),
    )


@app.post("/api/auth/login", response_model=AuthResponse)
def login(
    request: LoginRequest,
    response: Response,
    db: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    user = db.scalar(
        select(User).where(User.username == normalize_username(request.username))
    )
    if (
        user is None
        or not user.is_active
        or not verify_password(request.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
        )

    session_token, csrf_token = create_user_session(db, user)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=SESSION_LIFETIME_SECONDS,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/api",
    )
    return AuthResponse(
        username=user.username,
        csrf_token=csrf_token,
        is_admin=user.is_admin,
    )


@app.post("/api/auth/logout", status_code=204)
def logout(
    response: Response,
    authenticated: AuthenticatedSession = Depends(get_authenticated_session),
    _: None = Depends(require_csrf_token),
    db: Session = Depends(get_db_session),
) -> Response:
    db.delete(authenticated.session)
    db.commit()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        secure=get_settings().session_cookie_secure,
        httponly=True,
        samesite="lax",
        path="/api",
    )
    response.status_code = 204
    return response


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/auth/me", response_model=AuthResponse)
def get_current_user(
    authenticated: AuthenticatedSession = Depends(get_authenticated_session),
) -> AuthResponse:
    return AuthResponse(
        username=authenticated.user.username,
        csrf_token=authenticated.session.csrf_token,
        is_admin=authenticated.user.is_admin,
    )


@app.get(
    "/api/tools",
    response_model=ToolsResponse,
    dependencies=[Depends(get_authenticated_session)],
)
def get_available_tools() -> ToolsResponse:
    return ToolsResponse(tools=get_agent_tool_registry().describe_tools())


@app.get(
    "/api/usage",
    response_model=UsageResponse,
    dependencies=[Depends(get_authenticated_session)],
)
def get_provider_usage() -> UsageResponse:
    try:
        return get_usage_service().get_current_usage()
    except UsageServiceUnavailable as error:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "No provider usage data could be retrieved.",
                "errors": [
                    provider_error.model_dump() for provider_error in error.errors
                ],
            },
        ) from error


@app.post(
    "/api/responses",
    response_model=ResponsesResult,
    dependencies=[Depends(require_csrf_token)],
)
def create_response(
    request: ResponsesRequest,
) -> ResponsesResult:
    try:
        agent_provider = get_agent_provider()
        result = agent_provider.generate(
            [
                LLMMessage(role=message.role, content=message.content)
                for message in request.messages
            ]
        )
    except ModelError as error:
        raise HTTPException(
            status_code=502,
            detail="The agent model request failed.",
        ) from error

    return ResponsesResult(text=result.text, workflow=result.workflow)
