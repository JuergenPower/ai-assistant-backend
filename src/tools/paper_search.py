import json
from collections.abc import Mapping
from typing import Self, TypedDict

from langchain_core.tools import BaseTool, ToolException, tool
from pydantic import BaseModel, Field, model_validator

from services.openalex_client import OpenAlexClient
from services.usage_http import UsageProviderError

# Tool input = interface for the model
class PaperSearchInput(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=1500,
        description="Natural-language research question or topic to search for.",
    )
    year_from: int | None = Field(
        default=None,
        ge=1,
        description="Optional earliest publication year to include, inclusive.",
    )
    year_to: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Optional latest publication year to include, inclusive. Set only "
            "when the user explicitly asks for older or historical papers, or "
            "specifies an upper publication-year limit; otherwise leave unset."
        ),
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of results to return (1-10).",
    )

    @model_validator(mode="after")
    def validate_year_range(self) -> Self:
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise ValueError("year_from must be less than or equal to year_to.")
        return self

# Tool output definition
class PaperSearchResult(TypedDict):
    work_id: str
    title: str | None
    work_type: str
    relevance_score: float
    authors: list[str]
    publication_year: int | None
    abstract: str | None
    source_url: str | None

# Type conversion:
# OpenAlex provides abstracts as word-position indexes for legal reasons.
# Reassemble them in their original order for the agent.
def _reconstruct_abstract(index: object) -> str | None:
    if index is None:
        return None
    if not isinstance(index, dict) or any(
        not isinstance(word, str)
        or not isinstance(positions, list)
        or any(type(position) is not int or position < 0 for position in positions)
        for word, positions in index.items()
    ):
        raise ToolException("OpenAlex returned an invalid abstract index.")

    words_by_position = {
        position: word
        for word, positions in index.items()
        for position in positions
    }
    return " ".join(
        words_by_position[position] for position in sorted(words_by_position)
    ) or None

# Type conversion: get source URL from API response
def _get_source_url(work: Mapping[str, object]) -> str | None:
    for location_key in ("best_oa_location", "primary_location"):
        location = work.get(location_key)
        if location is None:
            continue
        if not isinstance(location, dict):
            raise ToolException("OpenAlex returned an invalid work location.")
        for url_key in ("landing_page_url", "pdf_url"):
            url = location.get(url_key)
            if url is not None and not isinstance(url, str):
                raise ToolException("OpenAlex returned an invalid source URL.")
            if url:
                return url

    open_access = work.get("open_access")
    if open_access is not None:
        if not isinstance(open_access, dict):
            raise ToolException("OpenAlex returned invalid open-access metadata.")
        oa_url = open_access.get("oa_url")
        if oa_url is not None and not isinstance(oa_url, str):
            raise ToolException("OpenAlex returned an invalid source URL.")
        if oa_url:
            return oa_url

    doi_url = work.get("doi")
    if doi_url is not None and not isinstance(doi_url, str):
        raise ToolException("OpenAlex returned an invalid DOI URL.")
    return doi_url

# Type conversion: get PaperSearchResult from API response
def _map_work(work: object) -> PaperSearchResult:
    if not isinstance(work, dict):
        raise ToolException("OpenAlex returned an invalid work record.")

    openalex_id = work.get("id")
    if (
        not isinstance(openalex_id, str)
        or not openalex_id.startswith("https://openalex.org/W")
    ):
        raise ToolException("OpenAlex returned a work without a valid work ID.")

    title = work.get("title")
    if title is not None and not isinstance(title, str):
        raise ToolException("OpenAlex returned an invalid work title.")

    work_type = work.get("type")
    if not isinstance(work_type, str):
        raise ToolException("OpenAlex returned an invalid work type.")

    relevance_score = work.get("relevance_score")
    if isinstance(relevance_score, bool) or not isinstance(
        relevance_score, (int, float)
    ):
        raise ToolException("OpenAlex returned an invalid relevance score.")

    publication_year = work.get("publication_year")
    if publication_year is not None and (
        isinstance(publication_year, bool) or not isinstance(publication_year, int)
    ):
        raise ToolException("OpenAlex returned an invalid publication year.")

    authorships = work.get("authorships")
    if not isinstance(authorships, list):
        raise ToolException("OpenAlex returned invalid authorship data.")

    authors: list[str] = []
    for authorship in authorships:
        if not isinstance(authorship, dict):
            raise ToolException("OpenAlex returned invalid authorship data.")
        author = authorship.get("author")
        if author is None:
            continue
        if not isinstance(author, dict):
            raise ToolException("OpenAlex returned invalid author data.")
        display_name = author.get("display_name")
        if display_name is not None and not isinstance(display_name, str):
            raise ToolException("OpenAlex returned an invalid author name.")
        if display_name:
            authors.append(display_name)

    return {
        "work_id": openalex_id.rsplit("/", maxsplit=1)[-1],
        "title": title,
        "work_type": work_type,
        "relevance_score": float(relevance_score),
        "authors": authors,
        "publication_year": publication_year,
        "abstract": _reconstruct_abstract(work.get("abstract_inverted_index")),
        "source_url": _get_source_url(work),
    }

# Tool factory
def create_paper_search_tool(client: OpenAlexClient) -> BaseTool:

    @tool(args_schema=PaperSearchInput)
    def paper_search(
        query: str,
        year_from: int | None = None,
        year_to: int | None = None,
        max_results: int = 5,
    ) -> str:
        """Find scholarly works by meaning using OpenAlex semantic search."""
        # Create API search parameters
        params: dict[str, str | int] = {
            "search.semantic": query,
            "per_page": max_results,
            "select": (
                "id,title,type,relevance_score,publication_year,authorships,"
                "abstract_inverted_index,"
                "best_oa_location,primary_location,open_access,doi"
            ),
        }
        year_filters: list[str] = []
        if year_from is not None:
            year_filters.append(f"publication_year:>{year_from - 1}")
        if year_to is not None:
            year_filters.append(f"publication_year:<{year_to + 1}")
        if year_filters:
            # OpenAlex inequalities are strict; shift inclusive year bounds by one.
            params["filter"] = ",".join(year_filters)

        # API call
        try:
            payload = client.search_works(params)
        except UsageProviderError as error:
            raise ToolException(error.message) from error

        # Convert response payload to PaperSearchResults
        if not isinstance(payload, dict):
            raise ToolException("OpenAlex returned an unexpected search response.")
        meta = payload.get("meta")
        results = payload.get("results")
        if (
            not isinstance(meta, dict)
            or isinstance(meta.get("count"), bool)
            or not isinstance(meta.get("count"), int)
            or not isinstance(results, list)
        ):
            raise ToolException("OpenAlex returned an unexpected search response.")

        return json.dumps(
            {
                "provider": "OpenAlex",
                "query": query,
                "total_results": meta["count"],
                "results": [_map_work(work) for work in results],
            },
            ensure_ascii=False,
        )

    return paper_search
