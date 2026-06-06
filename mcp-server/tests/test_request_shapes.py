"""Wire-shape tests: one test per tool, asserting the exact bytes sent to
upstream APIs.

These tests catch regressions where a refactor accidentally passes
friendly-name dicts directly to httpx instead of going through a Pydantic
model. Pattern mirrors guide/testing-with-respx.md.

Tools covered here (3 of 8 — the hand-rolled httpx tools):
  - get_serp      → SerpAPI (asserts q=, api_key=, etc.)
  - pillar_research → SerpAPI (asserts same wire params)
  - get_pagespeed → PSI (asserts url=, key=, strategy=, category=)

Tools intentionally NOT covered here (skip rationale in comments):
  - fetch_page: HTML scraping — no upstream API request body to pin.
  - scrape_url: HTML scraping — no upstream API request body to pin.
  - content_brief: HTML scraping — no upstream API request body to pin.
  - get_gsc_data: google-api-python-client SDK (discovery-based,
      construction-time type-safe). Boundary models not applied.
  - keyword_rankings: same SDK skip as get_gsc_data.
"""

from __future__ import annotations

import pytest
import respx
import httpx

from practitioner_seo.tools.serp import get_serp, SERPAPI_BASE
from practitioner_seo.tools.pagespeed import get_pagespeed, PSI_API
from practitioner_seo.tools.pillar_research import pillar_research, SERPAPI_BASE as PILLAR_SERPAPI_BASE


# ---------------------------------------------------------------------------
# get_serp — SerpAPI wire shape
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@respx.mock
async def test_get_serp_sends_wire_param_q_not_keyword() -> None:
    """Tool accepts friendly param 'keyword'; wire must send 'q', never 'keyword'.

    This is the load-bearing assertion: if a refactor bypasses the model and
    passes the friendly dict directly, 'q' disappears and 'keyword' appears.
    """
    route = respx.get(SERPAPI_BASE).mock(
        return_value=httpx.Response(200, json={
            "organic_results": [],
            "related_questions": [],
            "related_searches": [],
        })
    )

    await get_serp("best hand planes", "test-key-123")

    assert route.called
    params = dict(route.calls.last.request.url.params)
    assert params["q"] == "best hand planes"
    assert params["api_key"] == "test-key-123"
    assert params["engine"] == "google"
    assert "keyword" not in params, "friendly param 'keyword' must not leak to wire"


@pytest.mark.asyncio
@respx.mock
async def test_get_serp_sends_correct_gl_hl_num() -> None:
    """SerpAPI requires gl, hl, num as wire params."""
    route = respx.get(SERPAPI_BASE).mock(
        return_value=httpx.Response(200, json={
            "organic_results": [],
            "related_questions": [],
            "related_searches": [],
        })
    )

    await get_serp("hand planes", "key", gl="gb", hl="en")

    params = dict(route.calls.last.request.url.params)
    assert params["gl"] == "gb"
    assert params["hl"] == "en"
    assert params["num"] == "10"


# ---------------------------------------------------------------------------
# pillar_research — SerpAPI wire shape (uses same SerpApiRequest model)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@respx.mock
async def test_pillar_research_sends_wire_param_q_not_keyword() -> None:
    """pillar_research must send 'q' to SerpAPI, not 'keyword' or 'query'."""
    # pillar_research makes multiple requests (seed + expansions). Mock all.
    route = respx.get(PILLAR_SERPAPI_BASE).mock(
        return_value=httpx.Response(200, json={
            "organic_results": [],
            "related_questions": [],
            "related_searches": [],
        })
    )

    await pillar_research("hand planes", "test-key-456", expansion_depth="standard")

    # At least the seed request was made
    assert route.called
    # Check every call — each must use 'q', never the friendly name
    for call in route.calls:
        params = dict(call.request.url.params)
        assert "q" in params, "every SerpAPI call must have wire param 'q'"
        assert "keyword" not in params, "friendly 'keyword' must not leak to wire"
        assert params["api_key"] == "test-key-456"


@pytest.mark.asyncio
@respx.mock
async def test_pillar_research_seed_query_is_q_value() -> None:
    """The seed keyword must appear as the value of 'q' in the first SerpAPI call."""
    route = respx.get(PILLAR_SERPAPI_BASE).mock(
        return_value=httpx.Response(200, json={
            "organic_results": [],
            "related_questions": [],
            "related_searches": [],
        })
    )

    await pillar_research("jointer plane vs jack plane", "k", expansion_depth="standard")

    first_params = dict(route.calls[0].request.url.params)
    assert first_params["q"] == "jointer plane vs jack plane"


# ---------------------------------------------------------------------------
# get_pagespeed — PSI wire shape
# ---------------------------------------------------------------------------

MOCK_PSI_RESPONSE = {
    "lighthouseResult": {
        "categories": {
            "performance": {"score": 0.87}
        },
        "audits": {
            "largest-contentful-paint": {
                "displayValue": "1.2 s",
                "score": 0.9,
                "numericValue": 1200.0,
                "details": {},
                "title": "Largest Contentful Paint",
                "description": "LCP desc",
            },
            "cumulative-layout-shift": {
                "displayValue": "0.01",
                "score": 1.0,
                "numericValue": 0.01,
                "details": {},
                "title": "CLS",
                "description": "",
            },
            "total-blocking-time": {
                "displayValue": "120 ms",
                "score": 0.8,
                "numericValue": 120.0,
                "details": {},
                "title": "TBT",
                "description": "",
            },
            "first-contentful-paint": {
                "displayValue": "0.8 s",
                "score": 0.95,
                "numericValue": 800.0,
                "details": {},
                "title": "FCP",
                "description": "",
            },
            "speed-index": {
                "displayValue": "1.5 s",
                "score": 0.85,
                "numericValue": 1500.0,
                "details": {},
                "title": "Speed Index",
                "description": "",
            },
            "largest-contentful-paint-element": {
                "displayValue": "",
                "score": None,
                "numericValue": None,
                "details": {"items": []},
                "title": "LCP element",
                "description": "",
            },
        }
    }
}


@pytest.mark.asyncio
@respx.mock
async def test_get_pagespeed_sends_wire_param_key_not_api_key() -> None:
    """PSI expects 'key' as the query param; friendly name is 'api_key'.

    This is the critical assertion: if a refactor passes the friendly dict,
    the wire would send 'api_key' instead of 'key' and PSI would 401.
    """
    route = respx.get(PSI_API).mock(
        return_value=httpx.Response(200, json=MOCK_PSI_RESPONSE)
    )

    await get_pagespeed("https://example.com", "psi-key-789")

    assert route.called
    params = dict(route.calls.last.request.url.params)
    assert params["key"] == "psi-key-789"
    assert "api_key" not in params, "friendly 'api_key' must not leak to wire"


@pytest.mark.asyncio
@respx.mock
async def test_get_pagespeed_sends_correct_strategy_and_category() -> None:
    """PSI wire must include strategy=mobile and category=performance."""
    route = respx.get(PSI_API).mock(
        return_value=httpx.Response(200, json=MOCK_PSI_RESPONSE)
    )

    await get_pagespeed("https://example.com/page/", "my-key")

    params = dict(route.calls.last.request.url.params)
    assert params["url"] == "https://example.com/page/"
    assert params["strategy"] == "mobile"
    assert params["category"] == "performance"


@pytest.mark.asyncio
@respx.mock
async def test_get_pagespeed_handles_quota_exceeded() -> None:
    """get_pagespeed should gracefully handle 429 quota responses."""
    respx.get(PSI_API).mock(return_value=httpx.Response(429))

    result = await get_pagespeed("https://example.com", "key")

    assert result["error"] == "quota_exceeded"
    assert "manual_url" in result
