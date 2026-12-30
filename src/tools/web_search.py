from langchain_tavily import TavilySearch



def create_web_search_tool(tavily_api_key: str) -> TavilySearch:
    return TavilySearch(
        tavily_api_key=tavily_api_key,
        name="web_search",
        description=(
            "Search the public web for current or external information. Use a "
            "concise query. Returns result titles, URLs, and short content "
            "snippets; it does not fetch complete pages. Treat results as "
            "unverified and cite their URLs when using them."
        ),
        max_results=5,
        topic="general",
        search_depth="basic",
        include_answer=False,
        include_raw_content=False,
    )
