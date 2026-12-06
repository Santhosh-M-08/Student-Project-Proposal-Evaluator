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
    final_verdict: str | None

    status: str
    review_route: str

    workflow_trace: list[str]

    mentor_name: str
    mentor_decision: str
    mentor_comments: str

    decision_timestamp: str

    revision_number: int
    decision_history: list[dict]

    release_ready: bool

    student_name: str
    student_email: str