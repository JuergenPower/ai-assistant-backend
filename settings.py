import os
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, SecretStr


REQUIRED_ENVIRONMENT_VARIABLES = (
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "TAVILY_API_KEY",
    "OPENALEX_API_KEY",
    "BACKEND_ACCESS_TOKEN",
)


class SettingsConfigurationError(Exception):
    pass


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    openai_api_key: SecretStr
    openai_model: str
    tavily_api_key: SecretStr
    openalex_api_key: SecretStr
    backend_access_token: SecretStr
    openai_admin_key: SecretStr | None = None


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    environment = os.environ if environ is None else environ
    missing = [
        name
        for name in REQUIRED_ENVIRONMENT_VARIABLES
        if not environment.get(name, "").strip()
    ]
    if missing:
        raise SettingsConfigurationError(
            "Missing or empty required environment variables: "
            + ", ".join(missing)
        )

    admin_key = environment.get("OPENAI_ADMIN_KEY", "").strip()
    return Settings(
        openai_api_key=SecretStr(environment["OPENAI_API_KEY"]),
        openai_model=environment["OPENAI_MODEL"],
        tavily_api_key=SecretStr(environment["TAVILY_API_KEY"]),
        openalex_api_key=SecretStr(environment["OPENALEX_API_KEY"]),
        backend_access_token=SecretStr(environment["BACKEND_ACCESS_TOKEN"]),
        openai_admin_key=SecretStr(admin_key) if admin_key else None,
    )
