from agents.schemas import AgentReview, Finding
from agents.validation import (
    evidence_excerpts,
    normalize,
    resolve_citation_excerpts,
    validate_citations,
)

EVIDENCE = [
    {"evidence_id": "E3", "text": "1. Objectives. 2. Technical feasibility. Cite the test plan."},
    {"evidence_id": "E12", "text": "Printing: 300; consumables: 1,200. Lab use: zero if available."},
]


def review(evidence_id, quote):
    return AgentReview(
        verdict="recommended",
        summary="Sample review",
        findings=[Finding(claim="Sample claim", evidence_id=evidence_id, quote=quote)],
    )


def test_reference_codes_expand_to_exact_source_text():
    passages = evidence_excerpts(EVIDENCE[1])
    code = next(code for code, text in passages.items() if "consumables" in text)
    draft = review("E12", code)
    result = resolve_citation_excerpts(draft, EVIDENCE)
    assert result.findings[0].quote == "consumables: 1,200."
    assert draft.findings[0].quote == code
    assert validate_citations(result, EVIDENCE) == []


def test_unrelated_and_invented_codes_remain_blocked():
    for code in ("E3.Q1", "E12.Q999"):
        result = resolve_citation_excerpts(review("E12", code), EVIDENCE)
        assert validate_citations(result, EVIDENCE) == ["Unsupported quotation: E12"]


def test_spliced_quote_remains_blocked():
    result = resolve_citation_excerpts(
        review("E12", "consumables: 1,200. Printing: 300"),
        EVIDENCE,
    )
    assert validate_citations(result, EVIDENCE) == ["Unsupported quotation: E12"]


def test_verbatim_quote_still_works():
    result = resolve_citation_excerpts(
        review("E12", "Lab use: zero if available."),
        EVIDENCE,
    )
    assert validate_citations(result, EVIDENCE) == []


def test_all_displayed_excerpts_are_contiguous():
    source = {"evidence_id": "E2", "text": " ".join(f"word{i}" for i in range(100))}
    excerpts = evidence_excerpts(source)
    assert len(excerpts) > 1
    assert all(text in normalize(source["text"]) for text in excerpts.values())


def test_formatted_prompt_and_graph_registration_agree():
    from agents.evaluate import format_evidence
    from workflows.graph import register_review

    evidence = [dict(EVIDENCE[1], citation="budget_constraints.pdf, page 2")]
    code, quote = next(iter(evidence_excerpts(evidence[0]).items()))
    assert f"{code}: {quote}" in format_evidence(evidence)
    result = register_review({}, "budget_reviewer", review("E12", code), evidence)
    assert result["validation_errors"] == []
    assert result["reviews"]["budget_reviewer"]["findings"][0]["quote"] == quote
