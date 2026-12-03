import os

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent_workflow import build_agent_graph
from llm_types import LLMMessage
from tools.web_search import web_search


class AgentProviderConfigurationError(Exception):
    pass


class LangChainAgentProvider:
    def __init__(self) -> None:
        api_key = os.getenv("OPENAI_API_KEY")
        model = os.getenv("OPENAI_MODEL")
        if not api_key:
            raise AgentProviderConfigurationError("OPENAI_API_KEY is not configured.")
        if not model:
            raise AgentProviderConfigurationError("OPENAI_MODEL is not configured.")

        base_model = ChatOpenAI(
            api_key=SecretStr(api_key),
            model=model,
            use_responses_api=True,
        )
        self._agent = build_agent_graph(base_model, [web_search])

    def generate(self, messages: list[LLMMessage]) -> str:
        agent_messages: list[AnyMessage] = [
            HumanMessage(content=message["content"])
            if message["role"] == "user"
            else AIMessage(content=message["content"])
            for message in messages
        ]
        result = self._agent.invoke({"messages": agent_messages})  # pyright: ignore[reportUnknownMemberType]
        final_message = result["messages"][-1]
        if not isinstance(final_message, AIMessage):
            raise TypeError("The agent did not finish with an assistant message.")
        return final_message.text
