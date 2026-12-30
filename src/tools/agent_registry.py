from typing import Any

from langchain_core.tools import BaseTool
from pydantic import BaseModel

from services.openalex_client import OpenAlexClient
from tools.paper_search import create_paper_search_tool
from tools.web_extract import create_web_extract_tool
from tools.web_search import create_web_search_tool


class AgentToolInfo(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class AgentToolRegistry:
    def __init__(
        self,
        openalex_client: OpenAlexClient,
        tavily_api_key: str,
    ) -> None:
        self._tools: tuple[BaseTool, ...] = (
            create_web_search_tool(tavily_api_key),
            create_web_extract_tool(tavily_api_key),
            create_paper_search_tool(openalex_client),
        )

    @property
    def tools(self) -> tuple[BaseTool, ...]:
        return self._tools

    def describe_tools(self) -> list[AgentToolInfo]:
        descriptions: list[AgentToolInfo] = []
        for tool in self._tools:
            tool_call_schema = tool.tool_call_schema
            input_schema: dict[str, Any]
            if isinstance(tool_call_schema, dict):
                input_schema = tool_call_schema
            elif issubclass(tool_call_schema, BaseModel):
                input_schema = tool_call_schema.model_json_schema()
            else:
                input_schema = tool_call_schema.schema()
            descriptions.append(
                AgentToolInfo(
                    name=tool.name,
                    description=tool.description,
                    input_schema=input_schema,
                )
            )
        return descriptions
