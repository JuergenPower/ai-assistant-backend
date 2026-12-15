import os
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from agent_provider import LangChainAgentProvider
from main import app
from services.openalex_client import OpenAlexClient
from settings import load_settings
from test_support import ConfiguredTestCase, REQUIRED_TEST_ENVIRONMENT
from tools.agent_registry import AgentToolRegistry


class AgentProviderTests(unittest.TestCase):
    def test_provider_builds_model_then_resolves_registry(self) -> None:
        registry = Mock()
        registry.tools = ()
        registry_factory = Mock(return_value=registry)
        settings = load_settings(REQUIRED_TEST_ENVIRONMENT)

        with patch("agent_provider.ChatOpenAI") as chat_model_factory:
            with patch("agent_provider.build_agent_graph") as build_agent_graph:
                LangChainAgentProvider(settings, registry_factory)

        registry_factory.assert_called_once_with()
        chat_model_factory.assert_called_once()
        build_agent_graph.assert_called_once_with(
            chat_model_factory.return_value,
            (),
        )


class AgentToolRegistryTests(unittest.TestCase):
    def test_descriptions_include_model_call_schemas(self) -> None:
        registry = AgentToolRegistry(OpenAlexClient("test-key"), "test-key")

        tools = {tool.name: tool for tool in registry.describe_tools()}

        self.assertEqual(
            set(tools),
            {"web_search", "web_extract", "paper_search"},
        )
        self.assertIn("query", tools["web_search"].input_schema["properties"])
        self.assertIn("urls", tools["web_extract"].input_schema["properties"])
        self.assertIn("year_from", tools["paper_search"].input_schema["properties"])
        self.assertTrue(all(tool.description for tool in tools.values()))


class AgentToolsEndpointTests(ConfiguredTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client = TestClient(app)

    def test_endpoint_returns_registry_info_without_loading_agent_provider(self) -> None:
        with patch.dict(
            os.environ,
            {
                "BACKEND_ACCESS_TOKEN": "test-token",
                "TAVILY_API_KEY": "test-key",
            },
        ):
            registry = AgentToolRegistry(OpenAlexClient("test-key"), "test-key")
            with patch("main.get_agent_tool_registry", return_value=registry):
                with patch("main.get_agent_provider") as get_agent_provider:
                    response = self.client.get(
                        "/api/tools",
                        headers={"Authorization": "Bearer test-token"},
                    )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            [tool["name"] for tool in payload["tools"]],
            ["web_search", "web_extract", "paper_search"],
        )
        self.assertIn(
            "query",
            payload["tools"][0]["input_schema"]["properties"],
        )
        get_agent_provider.assert_not_called()

    def test_endpoint_requires_access_token(self) -> None:
        with patch.dict(os.environ, {"BACKEND_ACCESS_TOKEN": "expected-token"}):
            with patch("main.get_agent_tool_registry") as get_registry:
                response = self.client.get("/api/tools")

        self.assertEqual(response.status_code, 401)
        get_registry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
