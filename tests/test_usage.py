import os
import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app
from services.openalex_client import OpenAlexClient
from services.openalex_usage_client import OpenAlexUsageClient
from services.openai_usage_client import OpenAIUsageClient
from services.tavily_usage_client import TavilyUsageClient
from services.usage_http import UsageProviderError
from services.usage_models import (
    BillingPeriod,
    UsageData,
    UsageError,
    UsageResponse,
)
from services.usage_service import UsageService


class ProviderUsageClientTests(unittest.TestCase):
    def test_openalex_usage_maps_daily_budget_and_reset(self) -> None:
        openalex_response = {
            "rate_limit": {
                "daily_budget_usd": 1.0,
                "daily_used_usd": 0.15,
                "daily_remaining_usd": 0.85,
                "resets_at": "2026-12-15T00:00:00.000Z",
            }
        }

        with patch(
            "services.openalex_client.get_json",
            return_value=openalex_response,
        ) as get_json:
            usage, errors = OpenAlexUsageClient(
                OpenAlexClient("openalex-key")
            ).get_current_usage()

        self.assertEqual(usage.provider, "openalex")
        self.assertEqual(usage.scope, "api_key")
        self.assertEqual(usage.current_usage, 0.15)
        self.assertEqual(usage.limit, 1.0)
        self.assertEqual(usage.unit, "USD")
        self.assertEqual(usage.billing_period.type, "daily")
        self.assertEqual(
            usage.billing_period.end,
            datetime(2026, 12, 15, tzinfo=timezone.utc),
        )
        self.assertEqual(errors, [])
        get_json.assert_called_once_with(
            "openalex",
            "https://api.openalex.org/rate-limit",
            "openalex-key",
            None,
        )

    def test_openalex_usage_requires_an_api_key(self) -> None:
        with self.assertRaises(UsageProviderError) as context:
            OpenAlexUsageClient(OpenAlexClient(None)).get_current_usage()

        self.assertEqual(context.exception.code, "not_configured")

    def test_openalex_usage_rejects_an_invalid_response(self) -> None:
        with patch(
            "services.openalex_client.get_json",
            return_value={"rate_limit": {"daily_used_usd": "unknown"}},
        ):
            with self.assertRaises(UsageProviderError) as context:
                OpenAlexUsageClient(
                    OpenAlexClient("openalex-key")
                ).get_current_usage()

        self.assertEqual(
            context.exception.code,
            "invalid_provider_response",
        )

    def test_openai_usage_maps_costs_and_monthly_spend_limit(self) -> None:
        costs_response = {
            "data": [
                {
                    "results": [
                        {"amount": {"value": 0.23, "currency": "usd"}},
                        {"amount": {"value": 0.04, "currency": "usd"}},
                    ]
                }
            ],
            "has_more": False,
        }
        spend_limit_response = {
            "threshold_amount": 1000,
            "currency": "USD",
        }

        with patch(
            "services.openai_usage_client.get_json",
            side_effect=[costs_response, spend_limit_response],
        ) as get_json:
            usage, errors = OpenAIUsageClient("admin-key").get_current_usage()

        self.assertEqual(usage.provider, "openai")
        self.assertEqual(usage.current_usage, 0.27)
        self.assertEqual(usage.limit, 10.0)
        self.assertEqual(usage.unit, "USD")
        self.assertEqual(usage.scope, "organization")
        self.assertEqual(usage.billing_period.type, "calendar_month")
        self.assertEqual(errors, [])
        self.assertEqual(get_json.call_count, 2)

    def test_openai_usage_preserves_cost_if_spend_limit_is_forbidden(self) -> None:
        costs_response = {
            "data": [{"results": [{"amount": {"value": 0.23, "currency": "usd"}}]}],
            "has_more": False,
        }
        permission_error = UsageProviderError(
            "openai",
            "permission_denied",
            "OpenAI rejected the credentials or permissions.",
            403,
        )

        with patch(
            "services.openai_usage_client.get_json",
            side_effect=[costs_response, permission_error],
        ):
            usage, errors = OpenAIUsageClient("admin-key").get_current_usage()

        self.assertEqual(usage.current_usage, 0.23)
        self.assertIsNone(usage.limit)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].field, "limit")
        self.assertEqual(errors[0].code, "permission_denied")

    def test_tavily_usage_uses_account_plan_values(self) -> None:
        tavily_response = {
            "account": {
                "plan_usage": 7,
                "plan_limit": 1000,
                "paygo_usage": 0,
                "paygo_limit": 0,
            }
        }

        with patch(
            "services.tavily_usage_client.get_json",
            return_value=tavily_response,
        ):
            usage, errors = TavilyUsageClient("tavily-key").get_current_usage()

        self.assertEqual(usage.provider, "tavily")
        self.assertEqual(usage.current_usage, 7.0)
        self.assertEqual(usage.limit, 1000.0)
        self.assertEqual(usage.unit, "credits")
        self.assertEqual(usage.scope, "account_plan")
        self.assertEqual(usage.billing_period.type, "calendar_month")
        start = usage.billing_period.start
        self.assertIsNotNone(start)
        assert start is not None
        self.assertEqual(start.day, 1)
        self.assertEqual(
            usage.billing_period.label,
            start.strftime("%Y-%m"),
        )
        if start.month == 12:
            expected_end = date(start.year + 1, 1, 1)
        else:
            expected_end = date(start.year, start.month + 1, 1)
        self.assertEqual(usage.billing_period.end, expected_end)
        self.assertEqual(errors, [])


class UsageServiceTests(unittest.TestCase):
    def test_service_returns_successful_provider_data_and_surfaces_partial_errors(
        self,
    ) -> None:
        openai_usage = UsageData(
            provider="openai",
            scope="organization",
            current_usage=0.23,
            limit=10.0,
            unit="USD",
            billing_period=BillingPeriod(
                type="calendar_month",
                label="2026-12",
                start=datetime(2026, 12, 1, tzinfo=timezone.utc),
                end=datetime(2027, 1, 1, tzinfo=timezone.utc),
            ),
            retrieved_at=datetime(2026, 12, 8, 12, tzinfo=timezone.utc),
        )
        openalex_usage = UsageData(
            provider="openalex",
            scope="api_key",
            current_usage=0.15,
            limit=1.0,
            unit="USD",
            billing_period=BillingPeriod(
                type="daily",
                label="2026-12-08",
                start=datetime(2026, 12, 8, tzinfo=timezone.utc),
                end=datetime(2026, 12, 9, tzinfo=timezone.utc),
            ),
            retrieved_at=datetime(2026, 12, 8, 12, tzinfo=timezone.utc),
        )

        class SuccessfulClient:
            def get_current_usage(self) -> tuple[UsageData, list[UsageError]]:
                return openai_usage, []

        class FailingClient:
            def get_current_usage(self) -> tuple[UsageData, list[UsageError]]:
                raise UsageProviderError(
                    "tavily",
                    "permission_denied",
                    "Tavily rejected the credentials or permissions.",
                )

        class OpenAlexClient:
            def get_current_usage(self) -> tuple[UsageData, list[UsageError]]:
                return openalex_usage, []

        response = UsageService(
            SuccessfulClient(),
            FailingClient(),
            OpenAlexClient(),
        ).get_current_usage()

        self.assertEqual(
            [item.provider for item in response.usage],
            ["openai", "openalex"],
        )
        self.assertEqual(len(response.errors), 1)
        self.assertEqual(response.errors[0].provider, "tavily")


class UsageEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_usage_endpoint_returns_provider_data_with_valid_access_token(self) -> None:
        usage_response = UsageResponse(usage=[], errors=[])
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": "test-token"}):
            with patch("main.get_usage_service") as get_usage_service:
                get_usage_service.return_value.get_current_usage.return_value = (
                    usage_response
                )
                response = self.client.get(
                    "/api/usage",
                    headers={"Authorization": "Bearer test-token"},
                )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"usage": [], "errors": []})
