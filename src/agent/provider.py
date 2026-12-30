from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_openai import ChatOpenAI

from agent.types import LLMMessage
from agent.workflow import WorkflowStep, build_agent_graph
from config.settings import Settings
from tools.agent_registry import AgentToolRegistry


@dataclass
class AgentResult:
    text: str
    workflow: list[WorkflowStep]


class LangChainAgentProvider:
    def __init__(
        self,
        settings: Settings,
        tool_registry_factory: Callable[[], AgentToolRegistry],
    ) -> None:
        base_model = ChatOpenAI(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            use_responses_api=True,
            store=False,    # No need for OpenAI managed conversation context
        )
        self._agent = build_agent_graph(
            base_model,
            tool_registry_factory().tools,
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
