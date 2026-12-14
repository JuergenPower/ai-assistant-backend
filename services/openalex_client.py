from collections.abc import Mapping

from services.usage_http import UsageProviderError, get_json


class OpenAlexClient:
    _API_URL = "https://api.openalex.org"

    def __init__(self, api_key: str | None) -> None:
        self._api_key = api_key

    def get_rate_limit(self) -> dict[str, object]:
        return self._get_json("/rate-limit")

    def search_works(
        self,
        params: Mapping[str, str | int],
    ) -> dict[str, object]:
        return self._get_json("/works", params)

    def _get_json(
        self,
        path: str,
        params: Mapping[str, str | int] | None = None,
    ) -> dict[str, object]:
        if not self._api_key:
            raise UsageProviderError(
                "openalex",
                "not_configured",
                "OPENALEX_API_KEY is not configured.",
            )

        payload = get_json(
            "openalex",
            f"{self._API_URL}{path}",
            self._api_key,
            params,
        )
        if payload is None:
            raise UsageProviderError(
                "openalex",
                "invalid_provider_response",
                "OpenAlex returned an empty response.",
            )
        return payload
