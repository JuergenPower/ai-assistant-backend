import secrets
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langchain_core.exceptions import ModelError
from pydantic import BaseModel, Field

from agent_provider import LangChainAgentProvider
from agent_workflow import WorkflowStep
from llm_types import LLMMessage
from services.openalex_client import OpenAlexClient
from services.openalex_usage_client import OpenAlexUsageClient
from services.openai_usage_client import OpenAIUsageClient
from services.tavily_usage_client import TavilyUsageClient
from services.usage_models import UsageResponse
from services.usage_service import UsageService, UsageServiceUnavailable
from settings import Settings, load_settings
from tools.agent_registry import AgentToolInfo, AgentToolRegistry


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
bearer_scheme = HTTPBearer(auto_error=False)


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


def verify_backend_access_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> None:
    if (
        credentials is None
        or not secrets.compare_digest(
            credentials.credentials.encode("utf-8"),
            settings.backend_access_token.get_secret_value().encode("utf-8"),
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get(
    "/api/auth/validate",
    response_model=TokenValidationResult,
    dependencies=[Depends(verify_backend_access_token)],
)
def validate_access_token() -> TokenValidationResult:
    return TokenValidationResult(valid=True)


@app.get(
    "/api/tools",
    response_model=ToolsResponse,
    dependencies=[Depends(verify_backend_access_token)],
)
def get_available_tools() -> ToolsResponse:
    return ToolsResponse(tools=get_agent_tool_registry().describe_tools())


@app.get(
    "/api/usage",
    response_model=UsageResponse,
    dependencies=[Depends(verify_backend_access_token)],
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
    dependencies=[Depends(verify_backend_access_token)],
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
