import json
import unittest
from unittest.mock import patch

from langchain_core.tools import ToolException
from pydantic import ValidationError

from services.openalex_client import OpenAlexClient
from services.usage_http import UsageProviderError
from tools.paper_search import PaperSearchInput, create_paper_search_tool


class PaperSearchToolTests(unittest.TestCase):
    def test_search_maps_openalex_results_and_builds_request(self) -> None:
        payload = {
            "meta": {"count": 24},
            "results": [
                {
                    "id": "https://openalex.org/W123",
                    "title": "A test paper",
                    "type": "article",
                    "relevance_score": 0.91,
                    "publication_year": 2024,
                    "authorships": [
                        {"author": {"display_name": "Example Author"}},
                        {"author": {"display_name": "Second Author"}},
                    ],
                    "abstract_inverted_index": {
                        "test": [3],
                        "This": [0],
                        "abstract": [4],
                        "is": [1],
                        "a": [2],
                    },
                    "best_oa_location": {
                        "landing_page_url": "https://publisher.example/paper",
                        "pdf_url": "https://publisher.example/paper.pdf",
                    },
                    "primary_location": None,
                    "open_access": {"oa_url": "https://repository.example/paper"},
                    "doi": "https://doi.org/10.example/paper",
                }
            ],
        }
        with patch("services.openalex_client.get_json", return_value=payload) as get:
            result = json.loads(
                create_paper_search_tool(OpenAlexClient("test-key")).invoke(
                    {
                        "query": "language model tool use",
                        "year_from": 2022,
                        "year_to": 2024,
                        "max_results": 3,
                    }
                )
            )

        self.assertEqual(result["provider"], "OpenAlex")
        self.assertEqual(result["total_results"], 24)
        self.assertEqual(
            result["results"],
            [
                {
                    "work_id": "W123",
                    "title": "A test paper",
                    "work_type": "article",
                    "relevance_score": 0.91,
                    "authors": ["Example Author", "Second Author"],
                    "publication_year": 2024,
                    "abstract": "This is a test abstract",
                    "source_url": "https://publisher.example/paper",
                }
            ],
        )
        get.assert_called_once_with(
            "openalex",
            "https://api.openalex.org/works",
            "test-key",
            {
                "search.semantic": "language model tool use",
                "per_page": 3,
                "select": (
                    "id,title,type,relevance_score,publication_year,authorships,"
                    "abstract_inverted_index,"
                    "best_oa_location,primary_location,open_access,doi"
                ),
                "filter": "publication_year:>2021,publication_year:<2025",
            },
        )

    def test_search_requires_an_api_key(self) -> None:
        tool = create_paper_search_tool(OpenAlexClient(None))

        with self.assertRaises(ToolException):
            tool.invoke({"query": "research topic"})

    def test_search_surfaces_openalex_rate_limit(self) -> None:
        error = UsageProviderError(
            "openalex",
            "rate_limited",
            "OpenAlex rate limit was reached.",
        )
        tool = create_paper_search_tool(OpenAlexClient("test-key"))

        with patch("services.openalex_client.get_json", side_effect=error):
            with self.assertRaisesRegex(ToolException, "rate limit"):
                tool.invoke({"query": "research topic"})

    def test_input_rejects_reversed_year_range(self) -> None:
        with self.assertRaises(ValidationError):
            PaperSearchInput(query="research topic", year_from=2025, year_to=2020)

    def test_input_rejects_more_than_ten_results(self) -> None:
        with self.assertRaises(ValidationError):
            PaperSearchInput(query="research topic", max_results=11)


if __name__ == "__main__":
    unittest.main()
