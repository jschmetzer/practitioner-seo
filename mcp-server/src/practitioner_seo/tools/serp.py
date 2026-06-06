"""SERP analysis via SerpAPI.

Returns organic results, AI Overview presence and cited sources,
People Also Ask questions, and Knowledge Panel data for a keyword.
"""

from __future__ import annotations

from typing import Any

import httpx

from practitioner_seo.models import SerpApiRequest, SerpApiResponse


SERPAPI_BASE = "https://serpapi.com/search.json"


async def get_serp(
    keyword: str,
    serpapi_key: str,
    user_agent: str = "PractitionerSEO/0.1",
    gl: str = "us",
    hl: str = "en",
) -> dict[str, Any]:
    """Query SerpAPI for SERP data on a keyword.

    Args:
        keyword: The search query to analyze.
        serpapi_key: SerpAPI API key.
        user_agent: User-Agent for the request.
        gl: Google country code (default "us").
        hl: Google language code (default "en").

    Returns:
        Structured SERP data including organic results, AIO, PAA, and KP.
    """
    # Translate friendly names → wire names at the boundary.
    # SerpApiRequest has extra='forbid': a typo here is a ValidationError,
    # not a silent bad request to SerpAPI.
    request = SerpApiRequest(
        q=keyword,
        api_key=serpapi_key,
        engine="google",
        gl=gl,
        hl=hl,
        num=10,
    )

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(SERPAPI_BASE, params=request.to_wire())
        response.raise_for_status()

    # Parse through the response model. extra='ignore' means new SerpAPI
    # fields don't break us; accessing data.fieldName instead of data.get()
    # means our own typos are AttributeErrors, not silent empty strings.
    data = SerpApiResponse.model_validate(response.json())

    # Organic results — typed access through SerpOrganicResult
    organic = []
    for result in data.organic_results[:10]:
        organic.append({
            "position": result.position,
            "title": result.title,
            "url": result.link,
            "snippet": result.snippet,
            "displayed_url": result.displayed_link,
        })

    # AI Overview
    # NOTE: ai_overview and answer_box have variable inner shapes depending on
    # query type. The model carries them as dict[str, Any] — this is intentional.
    # See guide/pydantic-boundary.md §"Response shape varies by parameter".
    ai_overview: dict[str, Any] = {"present": False, "text": "", "cited_sources": []}
    for key in ("ai_overview", "answer_box"):
        block = getattr(data, key)
        if block is not None:
            ai_overview["present"] = True
            ai_overview["text"] = block.get("snippet", block.get("answer", ""))
            sources = block.get("sources", block.get("cited_sources", []))
            if isinstance(sources, list):
                for src in sources:
                    if isinstance(src, dict):
                        ai_overview["cited_sources"].append({
                            "title": src.get("title", ""),
                            "url": src.get("link", src.get("url", "")),
                            "domain": src.get("domain", src.get("source", "")),
                        })
            break

    # People Also Ask — typed access through SerpRelatedQuestion
    paa = []
    for item in data.related_questions:
        paa.append({
            "question": item.question,
            "snippet": item.snippet,
            "source": item.link,
        })

    # Knowledge Panel — typed access through SerpKnowledgeGraph
    knowledge_panel: dict[str, Any] = {"present": False}
    if data.knowledge_graph is not None:
        kg = data.knowledge_graph
        knowledge_panel = {
            "present": True,
            "title": kg.title,
            "type": kg.entity_type,
            "description": kg.description,
            "source": kg.source.link,
        }

    # Related searches — typed access through SerpRelatedSearch
    related_searches = [item.query for item in data.related_searches]

    return {
        "keyword": keyword,
        "organic_results": organic,
        "ai_overview": ai_overview,
        "people_also_ask": paa,
        "knowledge_panel": knowledge_panel,
        "related_searches": related_searches,
    }
