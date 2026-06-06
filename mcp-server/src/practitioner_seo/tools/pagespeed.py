"""PageSpeed Insights API integration.

Returns mobile lab data: performance score, LCP, CLS, TBT, FCP,
Speed Index, LCP element, and top Lighthouse opportunities.
"""

from __future__ import annotations

from typing import Any

import httpx

from practitioner_seo.models import PsiAuditMetric, PsiRequest, PsiResponse


PSI_API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


async def get_pagespeed(
    url: str,
    api_key: str,
) -> dict[str, Any]:
    """Run PageSpeed Insights analysis on a URL.

    Args:
        url: The URL to analyze.
        api_key: PageSpeed Insights API key (free from Google Cloud Console).

    Returns:
        Structured performance data with metrics, thresholds, and opportunities.
    """
    # Translate friendly names → wire names at the boundary.
    # PsiRequest has extra='forbid': a typo here is a ValidationError,
    # not a silent bad request to PSI.
    request = PsiRequest(
        url=url,
        key=api_key,
        strategy="mobile",
        category="performance",
    )

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.get(PSI_API, params=request.to_wire())

        if response.status_code == 429:
            return {
                "error": "quota_exceeded",
                "message": "PageSpeed Insights API quota exhausted.",
                "manual_url": (
                    f"https://pagespeed.web.dev/analysis"
                    f"?url={url}&form_factor=mobile"
                ),
            }

        response.raise_for_status()

    # Parse through the response model. extra='ignore' tolerates PSI adding
    # new top-level fields. lighthouseResult.audits is modeled as dict[str, Any]
    # (100+ variable audit keys — see guide/pydantic-boundary.md
    # §"Variable-keyed dicts"). We use PsiAuditMetric for type-safe access
    # to each individual audit entry.
    data = PsiResponse.model_validate(response.json())
    lighthouse = data.lighthouseResult
    categories = lighthouse.categories
    audits = lighthouse.audits

    # Performance score — typed access through PsiCategory
    performance_score = round((categories.performance.score or 0) * 100)

    # Core metrics — validate each individual audit entry for typed access.
    def _metric(audit_id: str) -> dict[str, Any]:
        raw = audits.get(audit_id, {})
        audit = PsiAuditMetric.model_validate(raw)
        return {
            "value": audit.displayValue,
            "score": audit.score,
            "numeric_value": audit.numericValue,
        }

    lcp = _metric("largest-contentful-paint")
    cls_metric = _metric("cumulative-layout-shift")
    tbt = _metric("total-blocking-time")
    fcp = _metric("first-contentful-paint")
    speed_index = _metric("speed-index")

    # LCP element — inner items shape varies per page; leave as dict.
    lcp_element_raw = audits.get("largest-contentful-paint-element", {})
    lcp_element_audit = PsiAuditMetric.model_validate(lcp_element_raw)
    lcp_element = ""
    items = lcp_element_audit.details.get("items", [])
    if items:
        node = items[0].get("node", {})
        lcp_element = node.get("snippet", node.get("nodeLabel", ""))

    # Top opportunities (sorted by estimated savings)
    opportunities = []
    for audit_id, audit_raw in audits.items():
        audit = PsiAuditMetric.model_validate(audit_raw)
        details = audit.details
        if details.get("type") == "opportunity":
            savings = details.get("overallSavingsMs", 0)
            if savings and savings > 0:
                opportunities.append({
                    "title": audit.title or audit_id,
                    "savings_ms": round(savings),
                    "description": audit.description,
                })

    opportunities.sort(key=lambda x: x["savings_ms"], reverse=True)

    return {
        "url": url,
        "performance_score": performance_score,
        "metrics": {
            "lcp": lcp,
            "cls": cls_metric,
            "tbt": tbt,
            "fcp": fcp,
            "speed_index": speed_index,
        },
        "lcp_element": lcp_element,
        "opportunities": opportunities[:5],
    }
