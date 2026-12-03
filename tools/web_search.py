from langchain_core.tools import tool


@tool
def web_search(query: str) -> str:
    """Provide a placeholder for web search; this tool does not access the internet."""
    return (
        "[MOCK SEARCH] No live search was performed. "
        f"A real search for {query!r} would return results here. "
        "Do not call this search tool mock more than once."
    )
