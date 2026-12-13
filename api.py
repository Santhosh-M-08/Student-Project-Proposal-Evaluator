import json
import logging

from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from config import BASE_DIR, SAMPLE_PROPOSALS_DIR

from workflows.approval import (
    start_evaluation,
    get_evaluation
)

from workflows.conflict_resolution import (
    REQUIRED_AGENTS
)


app = FastAPI(
    title="Student Project Proposal Evaluator API",
    description=(
        "API for multi-agent proposal evaluation "
        "and approved report delivery through n8n."
    ),
    version="1.0.0"
)


LOG_DIR = BASE_DIR / "logs"

LOG_DIR.mkdir(
    parents=True,
    exist_ok=True
)

logger = logging.getLogger(__name__)


# ==========================================
# REQUEST MODELS
# ==========================================

class EvaluationRequest(BaseModel):

    proposal_name: str
    student_name: str
    student_email: str


# ==========================================
# UTILITY FUNCTIONS
# ==========================================

def save_report(thread_id, state):

    report = {
        "evaluation_id": thread_id,
        **state
    }

    path = LOG_DIR / (
        f"evaluation_{thread_id}.json"
    )

    temporary_path = path.with_suffix(".tmp")

    temporary_path.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temporary_path.replace(path)


def load_evaluation(evaluation_id):

    try:

        return get_evaluation(
            str(evaluation_id)
        )

    except ValueError:

        raise HTTPException(
            status_code=404,
            detail="Evaluation not found"
        )


def get_summary(evaluation_id, state):

    return {
        "evaluation_id": str(evaluation_id),

        "proposal": Path(
            state["proposal_file"]
        ).name,

        "status": state.get("status"),

        "draft_verdict": state.get(
            "draft_verdict"
        ),

        "final_verdict": state.get(
            "final_verdict"
        ),

        "revision_number": state.get(
            "revision_number", 1
        ),

        "mentor": state.get("mentor_name"),

        "mentor_decision": state.get(
            "mentor_decision"
        ),

        "mentor_comments": state.get(
            "mentor_comments"
        ),

        "release_ready": state.get(
            "release_ready", False
        ),

        "budget_check": state.get(
            "budget_check", {}
        ),

        "validation_errors": state.get(
            "validation_errors", []
        ),

        "conflicts": state.get(
            "conflicts", []
        ),

        "escalation_reasons": state.get(
            "escalation_reasons", []
        ),

        "workflow_trace": state.get(
            "workflow_trace", []
        )
    }


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "service": "proposal-evaluator",
        "version": "1.0.0"
    }


# ==========================================
# AVAILABLE PROPOSALS
# ==========================================

@app.get("/proposals")
def list_proposals():

    proposals = sorted(
        path.name
        for path in SAMPLE_PROPOSALS_DIR.glob("*.pdf")
        if path.is_file()
    )

    return {
        "count": len(proposals),
        "proposals": proposals
    }


# ==========================================
# START EVALUATION
# ==========================================

@app.post("/evaluations", status_code=201)
def evaluate_proposal(
    request: EvaluationRequest
):

    # Only allow known sample proposal files.
    proposals = {
        path.name: path
        for path in SAMPLE_PROPOSALS_DIR.glob("*.pdf")
        if path.is_file()
    }

    proposal_path = proposals.get(
        request.proposal_name
    )

    if proposal_path is None:

        raise HTTPException(
            status_code=404,
            detail="Sample proposal not found"
        )

    if (
        not request.student_name.strip()
        or not request.student_email.strip()
    ):
        raise HTTPException(
            status_code=422,
            detail="Student name and email are required."
        )

    try:

        thread_id, state = start_evaluation(
            str(proposal_path),
            student_name=request.student_name,
            student_email=request.student_email
        )

        save_report(thread_id, state)

        return get_summary(
            thread_id,
            state
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )
    
    except Exception:

        logger.exception(
            "Evaluation execution failed"
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Evaluation failed. "
                "Check the server terminal."
            )
        )


# ==========================================
# RETRIEVE EVALUATION
# ==========================================

@app.get("/evaluations/{evaluation_id}")
def evaluation_status(
    evaluation_id: UUID
):

    state = load_evaluation(
        evaluation_id
    )

    return get_summary(
        evaluation_id,
        state
    )


# ==========================================
# RELEASE APPROVED EVALUATION
# ==========================================

@app.get(
    "/evaluations/{evaluation_id}/release"
)
def release_evaluation(
    evaluation_id: UUID
):

    state = load_evaluation(
        evaluation_id
    )

    # Mandatory human approval checks
    if (
        state.get("status") != "approved"
        or state.get("mentor_decision") != "approve"
        or state.get("release_ready") is not True
        or not state.get("mentor_name")
        or not state.get("decision_timestamp")
    ):

        raise HTTPException(
            status_code=403,
            detail=(
                "Report release blocked: "
                "mentor approval required."
            )
        )

    # Citation validation
    if state.get("validation_errors"):

        raise HTTPException(
            status_code=409,
            detail=(
                "Report release blocked: "
                "validation errors exist."
            )
        )

    # Ensure all required agents completed
    reviews = state.get("reviews", {})

    if any(
        agent not in reviews
        for agent in REQUIRED_AGENTS
    ):

        raise HTTPException(
            status_code=409,
            detail="Required agent reviews missing."
        )

    final_verdict = state.get("final_verdict")

    if final_verdict not in [
        "recommended",
        "revision_required",
        "not_recommended"
    ]:

        raise HTTPException(
            status_code=409,
            detail="Invalid final verdict."
        )

    budget = state.get(
        "budget_check", {}
    )

    requires_escalation = (
        budget.get("status") != "within_limit"
        or state.get("review_route") == "escalation"
        or state.get("conflicts")
        or state.get("escalation_reasons")
    )

    if (
        requires_escalation
        and final_verdict == "recommended"
    ):

        raise HTTPException(
            status_code=409,
            detail=(
                "Unresolved evaluation constraints "
                "prevent a positive recommendation."
            )
        )

    coordinator = reviews.get(
        "evaluation_coordinator", {}
    )

    proposal_name = Path(
        state["proposal_file"]
    ).name

    verdict_text = final_verdict.replace(
        "_", " "
    ).title()

    recommendations = "\n".join(
        f"- {item}"
        for item in coordinator.get(
            "recommendations", []
        )
    )

    evidence_map = {
        item["evidence_id"]: item
        for item in state.get("evidence", [])
    }

    citations = []

    for finding in coordinator.get("findings", []):

        evidence = evidence_map.get(
            finding.get("evidence_id")
        )

        if evidence:

            citations.append(
                f"- {finding.get('claim', '')}\n"
                f"  Source: {evidence['source']}, "
                f"Page {evidence['page']}\n"
                f"  Evidence: {finding.get('quote', '')}"
            )

    citation_text = "\n".join(citations)
    student_name = state.get(
        "student_name", ""
    ).strip()

    student_email = state.get(
        "student_email", ""
    ).strip()

    if not student_email:

        raise HTTPException(
            status_code=409,
            detail="No student email is associated with this evaluation."
        )

    subject = (
        f"Project Proposal Evaluation: "
        f"{verdict_text}"
    )

    email_body = f"""
Dear {student_name or "Student"},

Your project proposal evaluation has been
completed and reviewed by a mentor.

EVALUATION DETAILS
---------------------------
Evaluation ID: {evaluation_id}
Proposal: {proposal_name}
Revision: {state.get("revision_number", 1)}
Final Verdict: {verdict_text}

BUDGET ANALYSIS
---------------------------
Budget Limit: INR {budget.get("budget_limit")}
Requested Budget: INR {budget.get("requested_budget")}
Excess Amount: INR {budget.get("excess_amount")}
Budget Status: {budget.get("status")}

EVALUATION SUMMARY
---------------------------
{coordinator.get("summary", "")}

RECOMMENDATIONS
---------------------------
{recommendations or "No additional recommendations."}

SUPPORTING EVIDENCE
---------------------------
{citation_text or "No additional citations."}

MENTOR REVIEW
---------------------------
Mentor: {state.get("mentor_name")}
Decision: {state.get("mentor_decision")}
Comments: {state.get("mentor_comments")}
Reviewed At: {state.get("decision_timestamp")}

This evaluation report has been approved
for release. Approval of this report does
not automatically mean approval of the
student project.

Regards,
Student Project Proposal Evaluator
Automated Evaluation System
""".strip()

    return {
        "evaluation_id": str(evaluation_id),
        "proposal": proposal_name,
        "student_name": student_name,
        "recipient_email": student_email,
        "status": "approved",
        "release_ready": True,
        "final_verdict": final_verdict,
        "email_subject": subject,
        "email_body": email_body
    }

@app.get("/evaluations/{evaluation_id}/decision-notice")
def decision_notice(evaluation_id: UUID, decision: str, decided_at: str):
    state = load_evaluation(evaluation_id)
    statuses = {"revise": "revision_requested", "reject": "rejected"}
    if (
        decision not in statuses
        or state.get("status") != statuses[decision]
        or state.get("mentor_decision") != decision
        or not state.get("mentor_name")
        or not decided_at
        or state.get("decision_timestamp") != decided_at
        or state.get("release_ready") is not False
    ):
        raise HTTPException(status_code=409, detail="No matching mentor decision.")

    recipient = (state.get("student_email") or "").strip()
    if not recipient:
        raise HTTPException(status_code=409, detail="No student email is saved.")

    name = state.get("student_name") or "Student"
    label = "Revision requested" if decision == "revise" else "Proposal rejected"
    next_step = (
        "Please upload a revised PDF in the existing evaluation."
        if decision == "revise" else
        "This evaluation is closed."
    )
    comments = state.get("mentor_comments") or "No additional comments."
    proposal = Path(state["proposal_file"]).name
    return {
        "evaluation_id": str(evaluation_id),
        "recipient_email": recipient,
        "email_subject": f"Student proposal: {label}",
        "email_body": (
            f"Hello {name},\n\n"
            f"Mentor decision for {proposal}: {label}.\n\n"
            f"Mentor comments:\n{comments}\n\n"
            f"{next_step}\n\nEvaluation ID: {evaluation_id}"
        ),
    }
