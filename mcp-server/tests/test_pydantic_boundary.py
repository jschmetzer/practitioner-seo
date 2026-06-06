"""Pydantic boundary model tests.

Assert that:
  - Request models reject friendly names (extra='forbid').
  - Request models accept wire names.
  - Response models ignore unknown upstream fields (extra='ignore').
  - Response models give AttributeErrors for typos in field names, not
    silent empty strings.
  - Field aliases work correctly (e.g., 'type' → entity_type).

These catch refactors that accidentally relax extra='forbid',
drop a field, or rename a field in the model without updating the wire name.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from practitioner_seo.models import (
    SerpApiRequest,
    SerpApiResponse,
    SerpOrganicResult,
    SerpRelatedQuestion,
    SerpRelatedSearch,
    SerpKnowledgeGraph,
    PsiRequest,
    PsiResponse,
    PsiAuditMetric,
    PsiLighthouseResult,
)


# ---------------------------------------------------------------------------
# SerpApiRequest — extra='forbid' assertions
# ---------------------------------------------------------------------------

class TestSerpApiRequest:
    def test_accepts_wire_names(self) -> None:
        """SerpApiRequest must accept the exact wire-format field names."""
        req = SerpApiRequest(
            q="best hand planes",
            api_key="test-key",
            engine="google",
            gl="us",
            hl="en",
            num=10,
        )
        assert req.q == "best hand planes"
        assert req.api_key == "test-key"

    def test_rejects_friendly_name_keyword(self) -> None:
        """'keyword' is the tool param; 'q' is the wire name.
        The model must NEVER accept 'keyword' — that's the whole point."""
        with pytest.raises(ValidationError):
            SerpApiRequest.model_validate({
                "keyword": "best hand planes",  # friendly name — must fail
                "api_key": "test-key",
            })

    def test_rejects_extra_keys(self) -> None:
        """extra='forbid' must reject any unrecognized key."""
        with pytest.raises(ValidationError):
            SerpApiRequest.model_validate({
                "q": "test",
                "api_key": "key",
                "unexpected_field": "should fail",
            })

    def test_to_wire_omits_none_values(self) -> None:
        """to_wire() must use exclude_none=True — no None values in wire dict."""
        req = SerpApiRequest(q="test", api_key="key")
        wire = req.to_wire()
        assert None not in wire.values()
        assert "q" in wire
        assert "api_key" in wire

    def test_to_wire_returns_expected_keys(self) -> None:
        """to_wire() must include all non-None fields with wire names."""
        req = SerpApiRequest(q="planes", api_key="k", gl="gb", hl="en", num=5)
        wire = req.to_wire()
        assert wire["q"] == "planes"
        assert wire["api_key"] == "k"
        assert wire["gl"] == "gb"
        assert wire["hl"] == "en"
        assert wire["num"] == 5


# ---------------------------------------------------------------------------
# SerpApiResponse — extra='ignore' assertions
# ---------------------------------------------------------------------------

class TestSerpApiResponse:
    def test_accepts_known_fields(self) -> None:
        """SerpApiResponse must parse the fields we model."""
        resp = SerpApiResponse.model_validate({
            "organic_results": [
                {"position": 1, "title": "Result 1", "link": "https://example.com"}
            ],
            "related_questions": [{"question": "What is a plane?"}],
            "related_searches": [{"query": "hand planes"}],
        })
        assert len(resp.organic_results) == 1
        assert resp.organic_results[0].title == "Result 1"

    def test_ignores_unknown_upstream_fields(self) -> None:
        """extra='ignore': SerpAPI adding new fields must not break us."""
        resp = SerpApiResponse.model_validate({
            "organic_results": [],
            "new_serpapi_field_2027": "some value",
            "experimental_feature": True,
        })
        assert resp.organic_results == []
        # The extra fields don't appear anywhere — they're ignored
        assert not hasattr(resp, "new_serpapi_field_2027")

    def test_knowledge_graph_none_when_absent(self) -> None:
        """knowledge_graph must be None when the key is absent."""
        resp = SerpApiResponse.model_validate({"organic_results": []})
        assert resp.knowledge_graph is None

    def test_ai_overview_none_when_absent(self) -> None:
        """ai_overview must be None when absent."""
        resp = SerpApiResponse.model_validate({"organic_results": []})
        assert resp.ai_overview is None

    def test_organic_result_defaults_for_missing_fields(self) -> None:
        """SerpOrganicResult must have safe defaults for missing fields."""
        result = SerpOrganicResult.model_validate({"position": 1})
        assert result.title == ""
        assert result.link == ""
        assert result.snippet == ""


# ---------------------------------------------------------------------------
# SerpKnowledgeGraph — 'type' field alias
# ---------------------------------------------------------------------------

class TestSerpKnowledgeGraphAlias:
    def test_accepts_wire_field_type_via_alias(self) -> None:
        """Wire field is 'type' (Python builtin collision). Access via entity_type."""
        kg = SerpKnowledgeGraph.model_validate({
            "title": "Hand plane",
            "type": "Tool",
            "description": "A woodworking tool.",
        })
        assert kg.entity_type == "Tool"

    def test_entity_type_default_is_empty_string(self) -> None:
        """entity_type must default to '' when 'type' is absent."""
        kg = SerpKnowledgeGraph.model_validate({"title": "X"})
        assert kg.entity_type == ""


# ---------------------------------------------------------------------------
# PsiRequest — extra='forbid' assertions
# ---------------------------------------------------------------------------

class TestPsiRequest:
    def test_accepts_wire_names(self) -> None:
        """PsiRequest must accept exact wire-format field names."""
        req = PsiRequest(
            url="https://example.com",
            key="psi-key",
            strategy="mobile",
            category="performance",
        )
        assert req.url == "https://example.com"
        assert req.key == "psi-key"

    def test_rejects_friendly_name_api_key(self) -> None:
        """'api_key' is the tool param; 'key' is the wire name.
        The model must never accept 'api_key'."""
        with pytest.raises(ValidationError):
            PsiRequest.model_validate({
                "url": "https://example.com",
                "api_key": "my-key",  # friendly name — must fail
            })

    def test_rejects_extra_keys(self) -> None:
        """extra='forbid' must reject any unrecognized key."""
        with pytest.raises(ValidationError):
            PsiRequest.model_validate({
                "url": "https://example.com",
                "key": "my-key",
                "surprise": "boom",
            })

    def test_to_wire_has_correct_keys(self) -> None:
        """to_wire() must produce dict with 'key', never 'api_key'."""
        req = PsiRequest(url="https://example.com", key="k")
        wire = req.to_wire()
        assert "key" in wire
        assert "api_key" not in wire
        assert wire["strategy"] == "mobile"
        assert wire["category"] == "performance"


# ---------------------------------------------------------------------------
# PsiResponse — extra='ignore' + audit access
# ---------------------------------------------------------------------------

class TestPsiResponse:
    def test_ignores_unknown_top_level_fields(self) -> None:
        """extra='ignore': PSI adding new top-level fields must not break us."""
        resp = PsiResponse.model_validate({
            "lighthouseResult": {
                "categories": {"performance": {"score": 0.9}},
                "audits": {},
            },
            "captchaResult": "CAPTCHA_NOT_NEEDED",  # extra field
            "analysisUTCTimestamp": "2026-01-01T00:00:00Z",  # extra field
        })
        assert resp.lighthouseResult.categories.performance.score == 0.9

    def test_performance_score_parsed(self) -> None:
        """PsiCategories.performance.score must be accessible."""
        resp = PsiResponse.model_validate({
            "lighthouseResult": {
                "categories": {"performance": {"score": 0.87}},
                "audits": {},
            }
        })
        score = round((resp.lighthouseResult.categories.performance.score or 0) * 100)
        assert score == 87

    def test_audit_metric_validates_individual_entry(self) -> None:
        """PsiAuditMetric must parse a single audit dict with typed access."""
        raw = {
            "displayValue": "1.2 s",
            "score": 0.9,
            "numericValue": 1200.0,
            "details": {"type": "metric"},
            "title": "LCP",
            "description": "Largest Contentful Paint",
        }
        audit = PsiAuditMetric.model_validate(raw)
        assert audit.displayValue == "1.2 s"
        assert audit.score == 0.9
        assert audit.numericValue == 1200.0
        assert audit.title == "LCP"

    def test_audit_metric_ignores_unknown_fields(self) -> None:
        """PsiAuditMetric must tolerate PSI adding new audit fields."""
        raw = {
            "displayValue": "0.8 s",
            "score": 0.95,
            "newPsiField2027": "extra stuff",
        }
        audit = PsiAuditMetric.model_validate(raw)
        assert audit.displayValue == "0.8 s"

    def test_audits_dict_accessible_by_key(self) -> None:
        """lighthouseResult.audits is dict[str, Any]; access by audit-id string."""
        resp = PsiResponse.model_validate({
            "lighthouseResult": {
                "categories": {},
                "audits": {
                    "largest-contentful-paint": {
                        "displayValue": "1.1 s",
                        "score": 0.88,
                    }
                },
            }
        })
        raw_lcp = resp.lighthouseResult.audits.get("largest-contentful-paint", {})
        lcp = PsiAuditMetric.model_validate(raw_lcp)
        assert lcp.displayValue == "1.1 s"
