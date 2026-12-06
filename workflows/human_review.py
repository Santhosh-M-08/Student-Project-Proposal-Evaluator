from datetime import datetime, timezone
from pathlib import Path

from langgraph.types import interrupt

from workflows.conflict_resolution import (
    REQUIRED_AGENTS
)


def validate_decision(state, decision):

    action = decision.get("action")

    if action not in [
        "approve",
        "reject",
        "revise"
    ]:
        raise ValueError("Invalid mentor decision")

    if not decision.get("mentor", "").strip():
        raise ValueError("Mentor name is required")

    if not decision.get("comments", "").strip():
        raise ValueError("Mentor comments are required")

    if action == "approve":

        if state.get("validation_errors"):
            raise ValueError(
                "Cannot approve a report containing "
                "invalid citations or failed reviews. "
                "Reject it or request revision."
            )

        reviews = state.get("reviews", {})

        if any(
            agent not in reviews
            for agent in REQUIRED_AGENTS
        ):
            raise ValueError(
                "Required agent reviews are missing."
            )

        requires_escalation = (
            state.get("review_route") == "escalation"
            or state.get("escalation_reasons")
            or state.get("conflicts")
            or state.get("draft_verdict")
            == "needs_human_review"
            or state.get("budget_check", {}).get(
                "status"
            ) != "within_limit"
        )

        if requires_escalation:

            if decision.get("final_verdict") not in [
                "revision_required",
                "not_recommended"
            ]:

                raise ValueError(
                    "An escalated evaluation can only "
                    "be released with an explicit "
                    "revision_required or "
                    "not_recommended verdict."
                )


def approval_node(state):

    decision = interrupt({
        "type": "mentor_approval",

        "proposal_file": state["proposal_file"],

        "draft_verdict": state["draft_verdict"],

        "budget_check": state["budget_check"],

        "conflicts": state.get("conflicts", []),

        "escalation_reasons": state.get(
            "escalation_reasons", []
        ),

        "validation_errors": state.get(
            "validation_errors", []
        ),

        "allowed_actions": [
            "approve",
            "reject",
            "revise"
        ]
    })

    validate_decision(state, decision)

    action = decision["action"]

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    status = {
        "approve": "approved",
        "reject": "rejected",
        "revise": "revision_requested"
    }[action]

    final_verdict = None

    if action == "approve":

        if state.get("review_route") == "escalation":

            final_verdict = decision["final_verdict"]

        else:

            final_verdict = state["draft_verdict"]

    history = list(
        state.get("decision_history", [])
    )

    history.append({
        "revision_number": state.get(
            "revision_number", 1
        ),

        "proposal_file": state["proposal_file"],

        "mentor": decision["mentor"],

        "decision": action,

        "comments": decision["comments"],

        "draft_verdict": state["draft_verdict"],

        "final_verdict": final_verdict,

        "timestamp": timestamp
    })

    print(f"\n[HUMAN REVIEW] Decision: {action}")

    return {
        "mentor_name": decision["mentor"],

        "mentor_decision": action,

        "mentor_comments": decision["comments"],

        "decision_timestamp": timestamp,

        "decision_history": history,

        "status": status,

        "final_verdict": final_verdict,

        "release_ready": action == "approve",

        "workflow_trace": (
            state.get("workflow_trace", [])
            + ["mentor_" + action]
        )
    }


def route_after_approval(state):

    if state["mentor_decision"] == "revise":
        return "revision"

    return "finish"


def revision_node(state):

    response = interrupt({
        "type": "revised_proposal_required",

        "message": (
            "Submit a revised proposal PDF "
            "addressing the mentor's comments."
        ),

        "mentor_comments": state["mentor_comments"]
    })

    file_path = Path(
        response["proposal_file"]
    ).resolve()

    if (
        not file_path.is_file()
        or file_path.suffix.lower() != ".pdf"
    ):
        raise ValueError("Invalid proposal PDF")

    return {
        "proposal_file": str(file_path),

        "revision_number": (
            state.get("revision_number", 1) + 1
        ),

        "status": "evaluating",

        "mentor_decision": "",

        "mentor_name": "",

        "mentor_comments": "",

        "decision_timestamp": "",

        "release_ready": False,

        "final_verdict": None,

        "workflow_trace": (
            state.get("workflow_trace", [])
            + ["revision_submitted"]
        )
    }