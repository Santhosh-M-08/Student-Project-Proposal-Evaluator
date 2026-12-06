import pytest

from langgraph.graph import (
    StateGraph,
    START,
    END
)

from langgraph.types import Command

from langgraph.checkpoint.sqlite import (
    SqliteSaver
)

from workflows.state import EvaluationState

from workflows.human_review import (
    approval_node,
    validate_decision
)

from workflows.conflict_resolution import (
    REQUIRED_AGENTS
)


def create_state():

    return {
        "proposal_file": "sample.pdf",

        "status": "pending_mentor_approval",

        "draft_verdict": "recommended",

        "review_route": "standard_review",

        "budget_check": {
            "status": "within_limit"
        },

        "reviews": {
            agent: {
                "verdict": "recommended"
            }
            for agent in REQUIRED_AGENTS
        },

        "validation_errors": [],

        "conflicts": [],

        "escalation_reasons": [],

        "release_ready": False
    }


def create_decision(action):

    return {
        "action": action,

        "mentor": "Test Mentor",

        "comments": "Evaluation reviewed."
    }


def test_approval_allowed():

    validate_decision(
        create_state(),

        create_decision("approve")
    )


def test_invalid_citations_block_approval():

    state = create_state()

    state["validation_errors"] = [
        "Unsupported quotation"
    ]

    with pytest.raises(ValueError):

        validate_decision(
            state,

            create_decision("approve")
        )


def test_rejection_allowed():

    state = create_state()

    state["validation_errors"] = [
        "Unsupported quotation"
    ]

    validate_decision(
        state,

        create_decision("reject")
    )


def test_budget_violation_blocks_positive_approval():

    state = create_state()

    state["budget_check"]["status"] = (
        "over_budget"
    )

    state["review_route"] = "escalation"

    with pytest.raises(ValueError):

        validate_decision(
            state,

            create_decision("approve")
        )


def test_negative_evaluation_release():

    state = create_state()

    state["budget_check"]["status"] = (
        "over_budget"
    )

    state["review_route"] = "escalation"

    decision = create_decision("approve")

    decision["final_verdict"] = (
        "revision_required"
    )

    validate_decision(state, decision)


def test_persistent_approval(tmp_path):

    db_path = str(
        tmp_path / "test.sqlite3"
    )

    config = {
        "configurable": {
            "thread_id": "test-approval"
        }
    }

    def create_graph(checkpointer):

        builder = StateGraph(EvaluationState)

        builder.add_node(
            "mentor_approval",
            approval_node
        )

        builder.add_edge(
            START, "mentor_approval"
        )

        builder.add_edge(
            "mentor_approval", END
        )

        return builder.compile(
            checkpointer=checkpointer
        )

    with SqliteSaver.from_conn_string(
        db_path
    ) as saver:

        graph = create_graph(saver)

        graph.invoke(
            create_state(),
            config=config
        )

        assert (
            graph.get_state(config)
            .values["status"]
            == "pending_mentor_approval"
        )

    # Reopen the database to simulate
    # restarting the application.

    with SqliteSaver.from_conn_string(
        db_path
    ) as saver:

        graph = create_graph(saver)

        result = graph.invoke(
            Command(
                resume=create_decision(
                    "approve"
                )
            ),

            config=config
        )

        assert result["status"] == "approved"

        assert result["release_ready"] is True