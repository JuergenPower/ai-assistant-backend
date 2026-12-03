from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import START, MessagesState, StateGraph # type: ignore
from langgraph.graph.state import CompiledStateGraph # type: ignore
from langgraph.prebuilt import ToolNode, tools_condition

SYSTEM_PROMPT = (
    "You are a helpful personal assistant. Use web_search for questions that "
    "need current or external information. The search tool is currently a mock: "
    "clearly tell the user that its output is simulated and do not present it "
    "as verified information."
)


def build_agent_graph(
    base_model: BaseChatModel,
    tools: Sequence[BaseTool],
) -> CompiledStateGraph[MessagesState, None, MessagesState, MessagesState]:
    model_with_tools = base_model.bind_tools(tools)

    def call_model(state: MessagesState) -> MessagesState:
        response = model_with_tools.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        )
        return {"messages": [response]}

    graph_builder = StateGraph(MessagesState)
    graph_builder.add_node("assistant", call_model)  # pyright: ignore[reportUnknownMemberType]
    graph_builder.add_node("tools", ToolNode(tools)) # pyright: ignore[reportUnknownMemberType]
    graph_builder.add_edge(START, "assistant")
    graph_builder.add_conditional_edges("assistant", tools_condition)
    graph_builder.add_edge("tools", "assistant")
    return graph_builder.compile()  # pyright: ignore[reportUnknownMemberType]
