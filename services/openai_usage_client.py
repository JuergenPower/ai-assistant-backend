from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from services.usage_http import UsageProviderError, get_json
from services.usage_models import BillingPeriod, UsageData, UsageError


class OpenAIUsageClient:
    _COSTS_URL = "https://api.openai.com/v1/organization/costs"
    _SPEND_LIMIT_URL = "https://api.openai.com/v1/organization/spend_limit"

    def __init__(self, api_key: str | None) -> None:
        self._api_key = api_key

    def get_current_usage(self) -> tuple[UsageData, list[UsageError]]:
        if not self._api_key:
            raise UsageProviderError(
                "openai",
                "not_configured",
                "OPENAI_ADMIN_KEY is not configured.",
            )

        now = datetime.now(UTC)
        period_start = datetime(now.year, now.month, 1, tzinfo=UTC)
        if now.month == 12:
            period_end = datetime(now.year + 1, 1, 1, tzinfo=UTC)
        else:
            period_end = datetime(now.year, now.month + 1, 1, tzinfo=UTC)

        current_usage = self._get_monthly_cost(
            int(period_start.timestamp()),
            int(now.timestamp()),
        )
        limit, errors = self._get_spend_limit()

        return (
            UsageData(
                provider="openai",
                scope="organization",
                current_usage=current_usage,
                limit=limit,
                unit="USD",
                billing_period=BillingPeriod(
                    type="calendar_month",
                    label=period_start.strftime("%Y-%m"),
                    start=period_start,
                    end=period_end,
                ),
                retrieved_at=datetime.now(UTC),
            ),
            errors,
        )

    def _get_monthly_cost(self, start_time: int, end_time: int) -> float:
        if self._api_key is None:
            raise UsageProviderError(
                "openai",
                "not_configured",
                "OPENAI_ADMIN_KEY is not configured.",
            )

        params: dict[str, str | int] = {
            "start_time": start_time,
            "end_time": end_time,
            "bucket_width": "1d",
            "limit": 31,
        }
        seen_pages: set[str] = set()
        total = Decimal("0")
        currencies: set[str] = set()

        while True:
            payload = get_json(
                "openai",
                self._COSTS_URL,
                self._api_key,
                params,
            )
            if payload is None:
                raise UsageProviderError(
                    "openai",
                    "invalid_provider_response",
                    "OpenAI returned an empty costs response.",
                )

            buckets = payload.get("data")
            if not isinstance(buckets, list):
                raise UsageProviderError(
                    "openai",
                    "invalid_provider_response",
                    "OpenAI returned an unexpected costs response.",
                )

            for bucket in buckets:
                if not isinstance(bucket, dict):
                    raise self._invalid_cost_response()
                results = bucket.get("results")
                if not isinstance(results, list):
                    raise self._invalid_cost_response()
                for result in results:
                    if not isinstance(result, dict):
                        raise self._invalid_cost_response()
                    amount = result.get("amount")
                    if not isinstance(amount, dict):
                        raise self._invalid_cost_response()

                    value = amount.get("value")
                    currency = amount.get("currency")
                    if (
                        isinstance(value, bool)
                        or not isinstance(value, (int, float, str))
                        or not isinstance(currency, str)
                    ):
                        raise self._invalid_cost_response()
                    try:
                        total += Decimal(str(value))
                    except InvalidOperation as error:
                        raise self._invalid_cost_response() from error
                    currencies.add(currency.lower())

            if not payload.get("has_more", False):
                break

            next_page = payload.get("next_page")
            if not isinstance(next_page, str) or next_page in seen_pages:
                raise self._invalid_cost_response()
            seen_pages.add(next_page)
            params["page"] = next_page

        if currencies and currencies != {"usd"}:
            raise UsageProviderError(
                "openai",
                "unsupported_currency",
                "OpenAI returned costs in an unsupported currency.",
            )
        return float(total)

    def _get_spend_limit(self) -> tuple[float | None, list[UsageError]]:
        if self._api_key is None:
            return None, []

        try:
            payload = get_json(
                "openai",
                self._SPEND_LIMIT_URL,
                self._api_key,
                not_found_is_empty=True,
            )
        except UsageProviderError as error:
            return None, [
                UsageError(
                    provider="openai",
                    field="limit",
                    code=error.code,
                    message=error.message,
                )
            ]

        if payload is None:
            return None, []

        threshold_amount = payload.get("threshold_amount")
        currency = payload.get("currency")
        if (
            isinstance(threshold_amount, bool)
            or not isinstance(threshold_amount, (int, float))
            or currency != "USD"
        ):
            error = self._invalid_cost_response()
            return None, [
                UsageError(
                    provider="openai",
                    field="limit",
                    code=error.code,
                    message=error.message,
                )
            ]
        return float(threshold_amount) / 100, []

    @staticmethod
    def _invalid_cost_response() -> UsageProviderError:
        return UsageProviderError(
            "openai",
            "invalid_provider_response",
            "OpenAI returned an unexpected costs response.",
        )
