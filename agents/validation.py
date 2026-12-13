import re


def normalize(text):
    return " ".join(text.split())


def evidence_excerpts(item):
    """Make reference codes for short, contiguous excerpts of one passage."""
    evidence_id = item["evidence_id"]
    clauses = re.split(r"(?<=[.!?;])\s+", normalize(item["text"]))
    excerpts = {}
    for clause in clauses:
        words = clause.split()
        for start in range(0, len(words), 36):
            excerpt = " ".join(words[start:start + 36])
            if excerpt:
                excerpts[f"{evidence_id}.Q{len(excerpts) + 1}"] = excerpt
    return excerpts


def resolve_citation_excerpts(review, evidence):
    """Expand only exact excerpt codes belonging to the cited evidence ID."""
    by_id = {item["evidence_id"]: evidence_excerpts(item) for item in evidence}
    findings = []
    for finding in review.findings:
        excerpts = by_id.get(finding.evidence_id, {})
        quote = excerpts.get(finding.quote.strip())
        if quote is not None:
            finding = finding.model_copy(update={"quote": quote})
        findings.append(finding)
    return review.model_copy(update={"findings": findings})


def validate_citations(review, evidence):
    evidence_map = {
        item["evidence_id"]: item
        for item in evidence
    }

    errors = []

    if not review.findings:
        errors.append(
            "No evidence-backed findings provided."
        )

    for finding in review.findings:

        item = evidence_map.get(
            finding.evidence_id
        )

        if item is None:
            errors.append(
                f"Invalid evidence ID: "
                f"{finding.evidence_id}"
            )
            continue

        quote = normalize(finding.quote)

        original = normalize(item["text"])

        if not quote or quote not in original:
            errors.append(
                f"Unsupported quotation: "
                f"{finding.evidence_id}"
            )

    return errors


def extract_budget_limit(evidence):

    limits = set()

    for item in evidence:

        if item["source"] != "budget_constraints.pdf":
            continue

        matches = re.findall(
            r"budget ceiling is INR\s*([\d,]+)",
            normalize(item["text"]),
            flags=re.IGNORECASE
        )

        for match in matches:
            limits.add(
                int(match.replace(",", ""))
            )

    if len(limits) != 1:
        return None

    return limits.pop()


def extract_proposal_budget(proposal):

    match = re.search(
        r"total\s+(?:requested budget|"
        r"estimated cost|budget)"
        r"\s*(?:is|:)?\s*"
        r"(?:INR|Rs\.?|₹)\s*([\d,]+)",
        normalize(proposal),
        flags=re.IGNORECASE
    )

    if not match:
        return None

    return int(
        match.group(1).replace(",", "")
    )


def check_budget(proposal, evidence):

    limit = extract_budget_limit(evidence)

    requested = extract_proposal_budget(
        proposal
    )

    result = {
        "budget_limit": limit,
        "requested_budget": requested,
        "excess_amount": None,
        "status": "unknown"
    }

    if limit is None or requested is None:
        return result

    result["excess_amount"] = max(
        0, requested - limit
    )

    if requested > limit:
        result["status"] = "over_budget"
    else:
        result["status"] = "within_limit"

    return result