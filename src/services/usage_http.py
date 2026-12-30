from collections.abc import Mapping

import httpx


class UsageProviderError(Exception):
    def __init__(
        self,
        provider: str,
        code: str,
        message: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.code = code
        self.message = message
        self.status_code = status_code


def get_json(
    provider: str,
    url: str,
    api_key: str,
    params: Mapping[str, str | int] | None = None,
    not_found_is_empty: bool = False,
) -> dict[str, object] | None:
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            params=params,
            timeout=10.0,
        )
    except httpx.RequestError as error:
        raise UsageProviderError(
            provider,
            "provider_unavailable",
            f"Could not connect to {provider}.",
        ) from error

    if response.status_code == 404 and not_found_is_empty:
        return None
    if response.is_error:
        status_code = response.status_code
        if status_code in (401, 403):
            code = "permission_denied"
            message = f"{provider} rejected the credentials or permissions."
        elif status_code == 429:
            code = "rate_limited"
            message = f"{provider} rate limit was reached."
        else:
            code = "provider_error"
            message = f"{provider} returned HTTP {status_code}."
        raise UsageProviderError(provider, code, message, status_code)

    try:
        payload = response.json()
    except ValueError as error:
        raise UsageProviderError(
            provider,
            "invalid_provider_response",
            f"{provider} returned invalid JSON.",
        ) from error

    if not isinstance(payload, dict) or not all(
        isinstance(key, str) for key in payload
    ):
        raise UsageProviderError(
            provider,
            "invalid_provider_response",
            f"{provider} returned an unexpected response.",
        )
    return payload
