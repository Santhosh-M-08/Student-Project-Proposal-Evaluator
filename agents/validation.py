import re


def normalize(text):
    return " ".join(text.split())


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