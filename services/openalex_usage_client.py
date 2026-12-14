from datetime import UTC, datetime

from services.usage_http import UsageProviderError, get_json
from services.usage_models import BillingPeriod, UsageData, UsageError


class OpenAlexUsageClient:
    _USAGE_URL = "https://api.openalex.org/rate-limit"

    def __init__(self, api_key: str | None) -> None:
        self._api_key = api_key

    def get_current_usage(self) -> tuple[UsageData, list[UsageError]]:
        if not self._api_key:
            raise UsageProviderError(
                "openalex",
                "not_configured",
                "OPENALEX_API_KEY is not configured.",
            )

        payload = get_json("openalex", self._USAGE_URL, self._api_key)
        rate_limit = payload.get("rate_limit") if payload is not None else None
        if not isinstance(rate_limit, dict):
            raise self._invalid_usage_response()

        daily_budget = rate_limit.get("daily_budget_usd")
        daily_usage = rate_limit.get("daily_used_usd")
        resets_at = rate_limit.get("resets_at")
        if (
            isinstance(daily_budget, bool)
            or not isinstance(daily_budget, (int, float))
            or isinstance(daily_usage, bool)
            or not isinstance(daily_usage, (int, float))
            or not isinstance(resets_at, str)
        ):
            raise self._invalid_usage_response()

        try:
            parsed_period_end = datetime.fromisoformat(
                resets_at.replace("Z", "+00:00")
            )
        except ValueError as error:
            raise self._invalid_usage_response() from error
        if parsed_period_end.tzinfo is None:
            raise self._invalid_usage_response()
        period_end = parsed_period_end.astimezone(UTC)

        now = datetime.now(UTC)
        period_start = datetime(now.year, now.month, now.day, tzinfo=UTC)
        return (
            UsageData(
                provider="openalex",
                scope="api_key",
                current_usage=float(daily_usage),
                limit=float(daily_budget),
                unit="USD",
                billing_period=BillingPeriod(
                    type="daily",
                    label=period_start.strftime("%Y-%m-%d"),
                    start=period_start,
                    end=period_end,
                ),
                retrieved_at=now,
            ),
            [],
        )

    @staticmethod
    def _invalid_usage_response() -> UsageProviderError:
        return UsageProviderError(
            "openalex",
            "invalid_provider_response",
            "OpenAlex returned an unexpected usage response.",
        )
