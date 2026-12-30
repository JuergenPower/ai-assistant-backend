import os
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, SecretStr


REQUIRED_ENVIRONMENT_VARIABLES = (
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "TAVILY_API_KEY",
    "OPENALEX_API_KEY",
    "DATABASE_URL",
)


class SettingsConfigurationError(Exception):
    pass


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    openai_api_key: SecretStr
    openai_model: str
    tavily_api_key: SecretStr
    openalex_api_key: SecretStr
    database_url: SecretStr
    session_cookie_secure: bool
    openai_admin_key: SecretStr | None = None


def load_database_url(environ: Mapping[str, str] | None = None) -> SecretStr:
    environment = os.environ if environ is None else environ
    database_url = environment.get("DATABASE_URL", "").strip()
    if not database_url:
        raise SettingsConfigurationError(
            "Missing or empty required environment variable: DATABASE_URL"
        )
    return SecretStr(database_url)


def _load_boolean(
    name: str,
    value: str,
    *,
    default: bool,
) -> bool:
    normalized = value.strip().lower()
    if not normalized:
        return default
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise SettingsConfigurationError(
        f"Environment variable {name} must be a boolean value."
    )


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
        database_url=load_database_url(environment),
        session_cookie_secure=_load_boolean(
            "SESSION_COOKIE_SECURE",
            environment.get("SESSION_COOKIE_SECURE", ""),
            default=True,
        ),
        openai_admin_key=SecretStr(admin_key) if admin_key else None,
    )
