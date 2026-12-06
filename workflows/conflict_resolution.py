REQUIRED_AGENTS = [
    "proposal_analyst",
    "technical_reviewer",
    "budget_reviewer",
    "evaluation_coordinator"
]


def detect_conflicts(state):

    reviews = state.get("reviews", {})

    budget = state.get("budget_check", {})

    conflicts = []
    reasons = []

    coordinator = reviews.get(
        "evaluation_coordinator", {}
    )

    verdict = coordinator.get(
        "verdict",
        "needs_human_review"
    )

    # Check missing agent responses.

    for agent in REQUIRED_AGENTS:

        if agent not in reviews:
            reasons.append(
                f"Missing review from {agent}"
            )

    # Check citation validation.

    if state.get("validation_errors"):

        reasons.append(
            "One or more reviews failed validation"
        )

    # Deterministic budget enforcement.

    budget_status = budget.get(
        "status", "unknown"
    )

    if budget_status == "over_budget":

        conflicts.append(
            "Original proposal exceeds the "
            "departmental budget ceiling"
        )

        reasons.append(
            "Budget violation requires revision "
            "or documented departmental authorization"
        )

    elif budget_status != "within_limit":

        reasons.append(
            "Budget compliance could not be verified"
        )

    # Inspect individual agent reviews.

    for agent, review in reviews.items():

        if review.get("missing_information"):

            reasons.append(
                f"{agent}: Mandatory information "
                "requires verification"
            )

        if review.get("verdict") == "needs_human_review":

            reasons.append(
                f"{agent}: Requested human review"
            )

        for conflict in review.get("conflicts", []):

            conflicts.append(
                f"{agent}: {conflict}"
            )

    # Detect contradictory specialist verdicts.

    specialist_verdicts = {
        review.get("verdict")
        for name, review in reviews.items()
        if name != "evaluation_coordinator"
        and review.get("verdict")
    }

    if len(specialist_verdicts) > 1:

        conflicts.append(
            "Specialist agents returned "
            "different verdicts"
        )

    # Prevent favorable verdicts from overriding
    # mandatory budget constraints.

    if (
        budget_status == "over_budget"
        and verdict == "recommended"
    ):

        conflicts.append(
            "Coordinator recommendation "
            "contradicts the budget constraint"
        )

    if (
        verdict == "recommended"
        and any(
            v != "recommended"
            for v in specialist_verdicts
        )
    ):

        conflicts.append(
            "Coordinator recommendation "
            "conflicts with specialist verdicts"
        )

    # Conservatively escalate unresolved conflicts.

    if conflicts:

        reasons.append(
            "Detected conflicts require mentor review"
        )

    if reasons:

        verdict = "needs_human_review"

    return {
        "conflicts": list(dict.fromkeys(conflicts)),

        "escalation_reasons": list(
            dict.fromkeys(reasons)
        ),

        "draft_verdict": verdict
    }


def route_after_validation(state):

    if (
        state.get("escalation_reasons")
        or state.get("conflicts")
        or state.get("draft_verdict")
        == "needs_human_review"
    ):

        return "escalation"

    return "standard_review"