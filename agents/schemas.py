from typing import Literal

from pydantic import BaseModel, Field


Verdict = Literal[
    "recommended",
    "revision_required",
    "not_recommended",
    "needs_human_review"
]


class Finding(BaseModel):
    claim: str

    evidence_id: str

    quote: str


class AgentReview(BaseModel):
    verdict: Verdict

    summary: str

    findings: list[Finding] = Field(
        default_factory=list
    )

    missing_information: list[str] = Field(
        default_factory=list
    )

    recommendations: list[str] = Field(
        default_factory=list
    )

    conflicts: list[str] = Field(
        default_factory=list
    )