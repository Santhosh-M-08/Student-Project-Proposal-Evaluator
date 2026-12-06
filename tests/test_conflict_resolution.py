from workflows.conflict_resolution import (
    detect_conflicts,
    route_after_validation
)


def create_state():

    agents = [
        "proposal_analyst",
        "technical_reviewer",
        "budget_reviewer",
        "evaluation_coordinator"
    ]

    return {
        "reviews": {
            agent: {
                "verdict": "recommended",
                "missing_information": [],
                "conflicts": []
            }
            for agent in agents
        },

        "budget_check": {
            "budget_limit": 5000,
            "requested_budget": 1500,
            "excess_amount": 0,
            "status": "within_limit"
        },

        "validation_errors": []
    }


def test_valid_proposal():

    state = create_state()

    state.update(
        detect_conflicts(state)
    )

    assert state["draft_verdict"] == "recommended"

    assert (
        route_after_validation(state)
        == "standard_review"
    )


def test_budget_conflict():

    state = create_state()

    state["budget_check"] = {
        "budget_limit": 5000,
        "requested_budget": 8500,
        "excess_amount": 3500,
        "status": "over_budget"
    }

    state.update(
        detect_conflicts(state)
    )

    assert (
        state["draft_verdict"]
        == "needs_human_review"
    )

    assert (
        route_after_validation(state)
        == "escalation"
    )


def test_missing_evidence():

    state = create_state()

    state["reviews"]["technical_reviewer"][
        "missing_information"
    ] = ["Dataset permission"]

    state.update(
        detect_conflicts(state)
    )

    assert (
        route_after_validation(state)
        == "escalation"
    )


def test_specialist_unavailable():

    state = create_state()

    del state["reviews"]["technical_reviewer"]

    state.update(
        detect_conflicts(state)
    )

    assert (
        route_after_validation(state)
        == "escalation"
    )


def test_invalid_citation():

    state = create_state()

    state["validation_errors"] = [
        "Invalid evidence quotation"
    ]

    state.update(
        detect_conflicts(state)
    )

    assert (
        route_after_validation(state)
        == "escalation"
    )


def test_conflicting_verdicts():

    state = create_state()

    state["reviews"]["budget_reviewer"][
        "verdict"
    ] = "not_recommended"

    state.update(
        detect_conflicts(state)
    )

    assert state["conflicts"]

    assert (
        route_after_validation(state)
        == "escalation"
    )