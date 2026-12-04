import unittest
from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import (
    FakeMessagesListChatModel,
    LanguageModelInput,
)
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool, tool
from pydantic import Field
from typing_extensions import override

from agent_workflow import build_agent_graph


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
        result: dict[str, Any] = agent.invoke(  # pyright: ignore[reportUnknownMemberType]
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
        result: dict[str, Any] = agent.invoke(  # pyright: ignore[reportUnknownMemberType]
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


if __name__ == "__main__":
    unittest.main()
