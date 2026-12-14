import os
from dataclasses import dataclass

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent_workflow import WorkflowStep, build_agent_graph
from llm_types import LLMMessage
from services.openalex_client import OpenAlexClient
from tools.paper_search import create_paper_search_tool
from tools.web_extract import create_web_extract_tool
from tools.web_search import create_web_search_tool


class AgentProviderConfigurationError(Exception):
    pass


@dataclass
class AgentResult:
    text: str
    workflow: list[WorkflowStep]


class LangChainAgentProvider:
    def __init__(self, openalex_client: OpenAlexClient) -> None:
        api_key = os.getenv("OPENAI_API_KEY")
        model = os.getenv("OPENAI_MODEL")
        tavily_api_key = os.getenv("TAVILY_API_KEY")
        if not api_key:
            raise AgentProviderConfigurationError("OPENAI_API_KEY is not configured.")
        if not model:
            raise AgentProviderConfigurationError("OPENAI_MODEL is not configured.")
        if not tavily_api_key:
            raise AgentProviderConfigurationError("TAVILY_API_KEY is not configured.")

        base_model = ChatOpenAI(
            api_key=SecretStr(api_key),
            model=model,
            use_responses_api=True,
        )
        web_search = create_web_search_tool()
        web_extract = create_web_extract_tool()
        paper_search = create_paper_search_tool(openalex_client)
        self._agent = build_agent_graph(
            base_model,
            [web_search, web_extract, paper_search],
        )

    def generate(self, messages: list[LLMMessage]) -> AgentResult:
        agent_messages: list[AnyMessage] = [
            HumanMessage(content=message["content"])
            if message["role"] == "user"
            else AIMessage(content=message["content"])
            for message in messages
        ]
        result = self._agent.invoke(
            {
                "messages": agent_messages,
                "workflow": [
                    {
                        "node": "START",
                        "message": "Workflow Entry Point",
                        "status": "ok",
                    }
                ],
            },
            config={
                "run_name": "ai-assistant-backend",
                "metadata": {
                    "service": "ai-assistant-backend",
                    "component": "agent_workflow",
                },
            },
        )
        final_message = result["messages"][-1]
        if not isinstance(final_message, AIMessage):
            raise TypeError("The agent did not finish with an assistant message.")
        end_step: WorkflowStep = {
            "node": "END",
            "message": "Workflow exit point",
            "status": "ok",
        }
        return AgentResult(
            text=final_message.text,
            workflow=[*result["workflow"], end_step],
        )
