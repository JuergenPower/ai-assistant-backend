from threading import Lock
from time import monotonic
from typing import Protocol

from services.usage_http import UsageProviderError
from services.usage_models import UsageData, UsageError, UsageResponse


class UsageClient(Protocol):
    def get_current_usage(self) -> tuple[UsageData, list[UsageError]]: ...


class UsageServiceUnavailable(Exception):
    def __init__(self, errors: list[UsageError]) -> None:
        super().__init__("No provider usage data could be retrieved.")
        self.errors = errors


class UsageService:
    _CACHE_TTL_SECONDS = 180

    def __init__(
        self,
        openai_client: UsageClient,
        tavily_client: UsageClient,
        openalex_client: UsageClient,
    ) -> None:
        self._clients = (openai_client, tavily_client, openalex_client)
        self._cache_lock = Lock()
        self._cached_response: UsageResponse | None = None
        self._cached_at = 0.0

    def get_current_usage(self) -> UsageResponse:
        with self._cache_lock:
            if (
                self._cached_response is not None
                and monotonic() - self._cached_at < self._CACHE_TTL_SECONDS
            ):
                return self._cached_response

            usage: list[UsageData] = []
            errors: list[UsageError] = []
            for client in self._clients:
                try:
                    provider_usage, provider_errors = client.get_current_usage()
                except UsageProviderError as error:
                    errors.append(
                        UsageError(
                            provider=error.provider,
                            code=error.code,
                            message=error.message,
                        )
                    )
                else:
                    usage.append(provider_usage)
                    errors.extend(provider_errors)

            if not usage:
                raise UsageServiceUnavailable(errors)

            response = UsageResponse(usage=usage, errors=errors)
            self._cached_response = response
            self._cached_at = monotonic()
            return response
