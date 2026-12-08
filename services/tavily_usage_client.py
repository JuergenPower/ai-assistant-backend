from datetime import UTC, date, datetime

from services.usage_http import UsageProviderError, get_json
from services.usage_models import BillingPeriod, UsageData, UsageError


class TavilyUsageClient:
    _USAGE_URL = "https://api.tavily.com/usage"

    def __init__(self, api_key: str | None) -> None:
        self._api_key = api_key

    def get_current_usage(self) -> tuple[UsageData, list[UsageError]]:
        if not self._api_key:
            raise UsageProviderError(
                "tavily",
                "not_configured",
                "TAVILY_API_KEY is not configured.",
            )

        payload = get_json("tavily", self._USAGE_URL, self._api_key)
        if payload is None:
            raise UsageProviderError(
                "tavily",
                "invalid_provider_response",
                "Tavily returned an empty usage response.",
            )

        account = payload.get("account")
        if not isinstance(account, dict):
            raise UsageProviderError(
                "tavily",
                "invalid_provider_response",
                "Tavily returned an unexpected usage response.",
            )

        current_usage = account.get("plan_usage")
        limit = account.get("plan_limit")
        if (
            isinstance(current_usage, bool)
            or not isinstance(current_usage, (int, float))
            or (
                limit is not None
                and (
                    isinstance(limit, bool)
                    or not isinstance(limit, (int, float))
                )
            )
        ):
            raise UsageProviderError(
                "tavily",
                "invalid_provider_response",
                "Tavily returned an unexpected usage response.",
            )

        now = datetime.now(UTC)
        period_start = date(now.year, now.month, 1)
        if now.month == 12:
            period_end = date(now.year + 1, 1, 1)
        else:
            period_end = date(now.year, now.month + 1, 1)

        return (
            UsageData(
                provider="tavily",
                scope="account_plan",
                current_usage=float(current_usage),
                limit=float(limit) if limit is not None else None,
                unit="credits",
                billing_period=BillingPeriod(
                    type="calendar_month",
                    label=period_start.strftime("%Y-%m"),
                    start=period_start,
                    end=period_end,
                ),
                retrieved_at=datetime.now(UTC),
            ),
            [],
        )
