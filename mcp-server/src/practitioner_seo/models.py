"""Pydantic boundary models for Practitioner SEO MCP server.

Pattern: _StrictRequest (extra='forbid') for upstream API request shapes;
_LenientResponse (extra='ignore') for upstream API response shapes.

Wire-format field names live here. Friendly names live in the tool signatures.
See mcp-authoring-guide/guide/pydantic-boundary.md for the full pattern.

Decision-tree skips (tools with NO models here):
  - fetch_page: returns extracted HTML — no fixed wire schema (arbitrary HTML).
  - scrape_url: returns extracted HTML — no fixed wire schema (arbitrary HTML).
  - content_brief: fetches competitor HTML — no fixed wire schema.
  - get_gsc_data / keyword_rankings: use google-api-python-client
    (discovery-based SDK) which already gives construction-time type safety
    equivalent to Pydantic. Wrapping its typed response in our own models
    is duplicated work per the decision tree.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Base classes
# ---------------------------------------------------------------------------

class _StrictRequest(BaseModel):
    """Base for request bodies — unknown keys are an error."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    def to_wire(self) -> dict[str, Any]:
        """Dump for transport: omit None-valued optional fields entirely."""
        return self.model_dump(exclude_none=True)


class _LenientResponse(BaseModel):
    """Base for response payloads — unknown upstream fields are silently
    ignored so the model stays robust as the API adds fields, but every
    field WE read must be modeled (typos in our access code become
    AttributeErrors, not silent empty-string defaults from dict.get())."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


# ---------------------------------------------------------------------------
# SerpAPI — get_serp and pillar_research
# ---------------------------------------------------------------------------

class SerpApiRequest(_StrictRequest):
    """Wire-format query parameters for https://serpapi.com/search.json.

    Friendly names in tool signatures translate to these wire names at the
    boundary. For example: tool param `keyword` → wire param `q`.
    """
    q: str
    api_key: str
    engine: str = "google"
    gl: str = "us"
    hl: str = "en"
    num: int = 10


class SerpOrganicResult(_LenientResponse):
    """One entry from organic_results[]."""
    position: int | None = None
    title: str = ""
    link: str = ""
    snippet: str = ""
    displayed_link: str = ""


class SerpRelatedQuestion(_LenientResponse):
    """One entry from related_questions[]."""
    question: str = ""
    snippet: str = ""
    link: str = ""


class SerpRelatedSearch(_LenientResponse):
    """One entry from related_searches[]."""
    query: str = ""


class SerpKnowledgeGraphSource(_LenientResponse):
    link: str = ""


class SerpKnowledgeGraph(_LenientResponse):
    title: str = ""
    # NOTE: wire field is "type" — Python builtin collision, use alias.
    entity_type: str = Field(default="", alias="type")
    description: str = ""
    source: SerpKnowledgeGraphSource = Field(default_factory=SerpKnowledgeGraphSource)


class SerpAiOverview(_LenientResponse):
    """ai_overview or answer_box block. Shape varies by query type."""
    snippet: str = ""
    answer: str = ""
    # sources and cited_sources — field name varies by block type
    sources: list[dict[str, Any]] = Field(default_factory=list)
    cited_sources: list[dict[str, Any]] = Field(default_factory=list)


class SerpApiResponse(_LenientResponse):
    """Top-level SerpAPI response envelope.

    Note: organic_results, related_questions, etc. are modeled as lists
    of inner models. ai_overview / answer_box are deliberately left as
    dict[str, Any] here because their shape varies by query type and
    they overlap with each other — see serp.py for runtime discrimination.
    """
    organic_results: list[SerpOrganicResult] = Field(default_factory=list)
    related_questions: list[SerpRelatedQuestion] = Field(default_factory=list)
    related_searches: list[SerpRelatedSearch] = Field(default_factory=list)
    knowledge_graph: SerpKnowledgeGraph | None = None
    # ai_overview and answer_box have variable inner shapes — left as dict.
    # See guide/pydantic-boundary.md §"Response shape varies by parameter".
    ai_overview: dict[str, Any] | None = None
    answer_box: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# PageSpeed Insights — get_pagespeed
# ---------------------------------------------------------------------------

class PsiRequest(_StrictRequest):
    """Wire-format query parameters for PSI runPagespeed endpoint."""
    url: str
    key: str
    strategy: str = "mobile"
    category: str = "performance"


class PsiAuditMetric(_LenientResponse):
    """One audit entry from lighthouseResult.audits[id]."""
    displayValue: str = ""
    score: float | None = None
    numericValue: float | None = None
    # details is a nested dict; we only inspect it for 'type' and 'overallSavingsMs'
    details: dict[str, Any] = Field(default_factory=dict)
    title: str = ""
    description: str = ""


class PsiCategory(_LenientResponse):
    """One category from lighthouseResult.categories."""
    score: float | None = None


class PsiCategories(_LenientResponse):
    performance: PsiCategory = Field(default_factory=PsiCategory)


class PsiLighthouseResult(_LenientResponse):
    """lighthouseResult block from PSI response.

    Note: audits has 100+ variable audit IDs as keys — modeled as
    dict[str, Any] per guide/pydantic-boundary.md §"Variable-keyed dicts".
    We model the stable outer wrapper; access individual audits by string key.
    """
    categories: PsiCategories = Field(default_factory=PsiCategories)
    # 100+ variable audit keys — not feasible to model individually.
    audits: dict[str, Any] = Field(default_factory=dict)


class PsiResponse(_LenientResponse):
    """Top-level PSI API response."""
    lighthouseResult: PsiLighthouseResult = Field(
        default_factory=PsiLighthouseResult
    )
