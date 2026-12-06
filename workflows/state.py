from typing import TypedDict


class EvaluationState(TypedDict, total=False):

    proposal_file: str

    proposal: str

    evidence: list[dict]

    evidence_groups: dict

    budget_check: dict

    reviews: dict

    validated_reviews: dict

    validation_errors: list[str]

    conflicts: list[str]

    escalation_reasons: list[str]

    draft_verdict: str

    status: str

    review_route: str

    workflow_trace: list[str]