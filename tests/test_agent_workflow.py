import unittest
from collections.abc import Callable, Sequence
from typing import Any
from unittest.mock import patch

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import (
    FakeMessagesListChatModel,
    LanguageModelInput,
)
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool, ToolException, tool
from pydantic import Field
from typing_extensions import override

from agent.workflow import (
    ASSISTANT_NODE,
    TAVILY_LIMIT_NODE,
    TAVILY_USAGE_NODE,
    TOOLS_NODE,
    build_agent_graph,
)
from services.openalex_client import OpenAlexClient
from tools.paper_search import create_paper_search_tool


class ToolCallingFakeChatModel(FakeMessagesListChatModel):
    seen_messages: list[list[BaseMessage]] = Field(
        default_factory=lambda: list[list[BaseMessage]](), exclude=True
    )

    @override
    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type[Any] | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self

    @override
    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen_messages.append(messages)
        return super()._generate(
            messages,
            stop=stop,
            run_manager=run_manager,
            **kwargs,
        )


class AgentWorkflowTests(unittest.TestCase):
    def test_agent_executes_paper_search_tool(self) -> None:
        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "paper_search",
                            "args": {
                                "query": "agentic research workflows",
                                "year_from": 2024,
                                "max_results": 2,
                            },
                            "id": "paper-search-1",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="A paper was found."),
            ]
        )

        response = {
                "meta": {"count": 1},
                "results": [
                    {
                        "id": "https://openalex.org/W123",
                        "title": "A test paper",
                        "type": "article",
                        "relevance_score": 0.91,
                        "publication_year": 2024,
                        "authorships": [],
                        "abstract_inverted_index": None,
                        "best_oa_location": {
                            "landing_page_url": "https://publisher.example/paper"
                        },
                        "primary_location": None,
                        "open_access": None,
                        "doi": None,
                    }
                ],
            }
        agent = build_agent_graph(
            model,
            [create_paper_search_tool(OpenAlexClient("test-key"))],
        )
        with patch(
            "services.openalex_client.get_json",
            return_value=response,
        ):
            result: dict[str, Any] = agent.invoke(
                {
                    "messages": [
                        HumanMessage(content="Find papers about agentic workflows.")
                    ]
                },
                version="v1",
            )

        tool_message = model.seen_messages[1][-1]
        self.assertIsInstance(tool_message, ToolMessage)
        self.assertIn('"work_id": "W123"', str(tool_message.content))
        self.assertIn("https://publisher.example/paper", str(tool_message.content))
        self.assertEqual(
            [step["node"] for step in result["workflow"]],
            [ASSISTANT_NODE, TOOLS_NODE, ASSISTANT_NODE],
        )

    def test_agent_executes_tool_call_then_returns_final_answer(self) -> None:
        searched_queries: list[str] = []

        @tool
        def mock_search(query: str) -> str:
            """Return mock search results for a query."""
            searched_queries.append(query)
            return "Simulated search result"

        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "mock_search",
                            "args": {"query": "LangGraph"},
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="The search returned simulated data."),
            ]
        )

        agent = build_agent_graph(model, [mock_search])
        result: dict[str, Any] = agent.invoke(
            {"messages": [HumanMessage(content="Search for LangGraph.")]},
            version="v1",
        )

        self.assertEqual(searched_queries, ["LangGraph"])
        self.assertEqual(len(model.seen_messages), 2)
        self.assertIsInstance(model.seen_messages[1][-1], ToolMessage)
        self.assertEqual(
            model.seen_messages[1][-1].content,
            "Simulated search result",
        )
        self.assertEqual(
            result["messages"][-1].content,
            "The search returned simulated data.",
        )

    def test_agent_returns_tool_exception_to_model(self) -> None:
        @tool
        def failing_search(query: str) -> str:
            """Search an external provider."""
            raise ToolException("The external provider is rate limited.")

        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "failing_search",
                            "args": {"query": "LangGraph"},
                            "id": "call-failing-search",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="The provider is temporarily unavailable."),
            ]
        )
        agent = build_agent_graph(model, [failing_search])
        result: dict[str, Any] = agent.invoke(
            {"messages": [HumanMessage(content="Search for LangGraph.")]},
            version="v1",
        )

        tool_message = model.seen_messages[1][-1]
        assert isinstance(tool_message, ToolMessage)
        self.assertEqual(tool_message.status, "error")
        self.assertIn("rate limited", str(tool_message.content))
        self.assertEqual(
            result["messages"][-1].content,
            "The provider is temporarily unavailable.",
        )

    def test_only_one_paper_search_runs_per_model_response(self) -> None:
        paper_search_queries: list[str] = []
        other_tool_queries: list[str] = []

        @tool
        def paper_search(query: str) -> str:
            """Search scholarly literature."""
            paper_search_queries.append(query)
            return f"Paper results for {query}"

        @tool
        def other_lookup(query: str) -> str:
            """Look up other information."""
            other_tool_queries.append(query)
            return f"Lookup result for {query}"

        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "paper_search",
                            "args": {"query": "first"},
                            "id": "paper-1",
                            "type": "tool_call",
                        },
                        {
                            "name": "paper_search",
                            "args": {"query": "duplicate"},
                            "id": "paper-2",
                            "type": "tool_call",
                        },
                        {
                            "name": "other_lookup",
                            "args": {"query": "independent"},
                            "id": "other-1",
                            "type": "tool_call",
                        },
                        {
                            "name": "paper_search",
                            "args": {"query": "another duplicate"},
                            "id": "paper-3",
                            "type": "tool_call",
                        },
                    ],
                ),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "paper_search",
                            "args": {"query": "later turn"},
                            "id": "paper-4",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="Searches completed."),
            ]
        )
        agent = build_agent_graph(model, [paper_search, other_lookup])
        result: dict[str, Any] = agent.invoke(
            {"messages": [HumanMessage(content="Find relevant research.")]},
            version="v1",
        )

        self.assertIn("at most one paper_search call", model.seen_messages[0][0].content)
        self.assertEqual(paper_search_queries, ["first", "later turn"])
        self.assertEqual(other_tool_queries, ["independent"])

        first_batch_messages = [
            message
            for message in model.seen_messages[1]
            if isinstance(message, ToolMessage)
        ]
        self.assertEqual(
            [message.tool_call_id for message in first_batch_messages],
            ["paper-1", "other-1"],
        )
        first_assistant_message = next(
            message
            for message in model.seen_messages[1]
            if isinstance(message, AIMessage) and message.tool_calls
        )
        self.assertEqual(
            [call["id"] for call in first_assistant_message.tool_calls],
            ["paper-1", "other-1"],
        )
        self.assertEqual(
            result["messages"][-1].content,
            "Searches completed.",
        )

    def test_agent_does_not_swallow_unexpected_tool_errors(self) -> None:
        @tool
        def buggy_search(query: str) -> str:
            """Search for a query."""
            raise RuntimeError("Unexpected implementation error.")

        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "buggy_search",
                            "args": {"query": "LangGraph"},
                            "id": "call-buggy-search",
                            "type": "tool_call",
                        }
                    ],
                )
            ]
        )
        agent = build_agent_graph(model, [buggy_search])

        with self.assertRaisesRegex(RuntimeError, "implementation error"):
            agent.invoke(
                {"messages": [HumanMessage(content="Search for LangGraph.")]},
                version="v1",
            )

    def test_agent_searches_extracts_page_then_returns_final_answer(self) -> None:
        tool_steps: list[str] = []
        extracted_urls: list[list[str]] = []

        @tool
        def mock_search(query: str) -> str:
            """Find relevant pages for a query."""
            tool_steps.append("search")
            return "A result about LangGraph: https://example.com/langgraph"

        @tool
        def mock_extract(urls: list[str]) -> str:
            """Extract page content from one or more URLs."""
            tool_steps.append("extract")
            extracted_urls.append(urls)
            return "Detailed page content about LangGraph."

        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "mock_search",
                            "args": {"query": "LangGraph"},
                            "id": "call-search",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "mock_extract",
                            "args": {"urls": ["https://example.com/langgraph"]},
                            "id": "call-extract",
                            "type": "tool_call",
                        }
                    ],
                ),
                AIMessage(content="The page contains detailed LangGraph information."),
            ]
        )

        agent = build_agent_graph(model, [mock_search, mock_extract])
        result: dict[str, Any] = agent.invoke(
            {"messages": [HumanMessage(content="Find detailed information on LangGraph.")]},
            version="v1",
        )

        self.assertEqual(tool_steps, ["search", "extract"])
        self.assertEqual(extracted_urls, [["https://example.com/langgraph"]])
        self.assertEqual(len(model.seen_messages), 3)
        self.assertEqual(
            [
                message.name
                for message in model.seen_messages[2]
                if isinstance(message, ToolMessage)
            ],
            ["mock_search", "mock_extract"],
        )
        self.assertEqual(
            result["messages"][-1].content,
            "The page contains detailed LangGraph information.",
        )

    def test_tavily_credit_limit_weights_searches_and_extract_urls(self) -> None:
        executed_queries: list[str] = []
        extracted_url_batches: list[list[str]] = []

        @tool
        def web_search(query: str) -> str:
            """Search for a query."""
            executed_queries.append(query)
            return "Search result"

        @tool
        def web_extract(urls: list[str]) -> str:
            """Extract content from URLs."""
            extracted_url_batches.append(urls)
            return "Extracted page content"

        def tool_call(name: str, args: dict[str, Any], call_id: str) -> dict[str, Any]:
            return {
                "name": name,
                "args": args,
                "id": call_id,
                "type": "tool_call",
            }

        urls = [f"https://example.com/{index}" for index in range(1, 21)]
        model = ToolCallingFakeChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        tool_call("web_search", {"query": "first"}, "search-1"),
                        tool_call("web_search", {"query": "second"}, "search-2"),
                        tool_call("web_extract", {"urls": urls}, "extract-1"),
                    ],
                ),
                AIMessage(
                    content="",
                    tool_calls=[
                        tool_call(
                            "web_extract",
                            {"urls": ["https://example.com/21"]},
                            "extract-2",
                        )
                    ],
                ),
                AIMessage(content="I reached the Tavily credit limit."),
            ]
        )

        agent = build_agent_graph(model, [web_search, web_extract])
        result: dict[str, Any] = agent.invoke(
            {"messages": [HumanMessage(content="Search and extract pages.")]},
            version="v1",
        )

        self.assertEqual(sorted(executed_queries), ["first", "second"])
        self.assertEqual(extracted_url_batches, [urls])
        self.assertEqual(len(model.seen_messages), 3)
        limit_message = model.seen_messages[2][-1]
        self.assertIsInstance(limit_message, ToolMessage)
        self.assertEqual(limit_message.name, "web_extract")
        self.assertIn("Tavily credit limit reached", str(limit_message.content))
        self.assertIn("share a budget of 6.0 credits", str(limit_message.content))
        self.assertIn("from 6.0 to 6.2 credits", str(limit_message.content))
        self.assertEqual(
            result["messages"][-1].content,
            "I reached the Tavily credit limit.",
        )
        self.assertEqual(
            [step["node"] for step in result["workflow"]],
            [
                ASSISTANT_NODE,
                TAVILY_USAGE_NODE,
                TOOLS_NODE,
                ASSISTANT_NODE,
                TAVILY_LIMIT_NODE,
                ASSISTANT_NODE,
            ],
        )
        self.assertEqual(result["workflow"][4]["status"], "error")


if __name__ == "__main__":
    unittest.main()
