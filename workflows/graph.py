import argparse
import json
import time

from workflows.human_review import (
    approval_node,
    route_after_approval,
    revision_node
)

from pathlib import Path

from crewai import Crew, Process, agent, agent

from langgraph.graph import (
    StateGraph,
    START,
    END
)

from workflows.state import EvaluationState

from workflows.conflict_resolution import (
    detect_conflicts,
    route_after_validation
)

from agents.schemas import AgentReview

from agents.evaluate import (
    load_proposal,
    collect_evidence,
    format_evidence,
    create_task
)

from agents.validation import (
    resolve_citation_excerpts,
    validate_citations,
    check_budget
)

from agents.proposal_analyst import (
    create_proposal_analyst
)

from agents.budget_reviewer import (
    create_budget_reviewer
)

from agents.evaluation_coordinator import (
    create_evaluation_coordinator
)

from specialist_service.client import (
    request_technical_review
)


def trace(state, name):

    print(f"\n[LANGGRAPH] Executing: {name}")

    return state.get(
        "workflow_trace", []
    ) + [name]


# ----------------------------------------
# NODE 1: Load proposal and retrieve evidence
# ----------------------------------------

def prepare_node(state):

    proposal = load_proposal(
        state["proposal_file"]
    )

    evidence, groups = collect_evidence()

    budget = check_budget(
        proposal,
        evidence
    )

    return {
        "proposal": proposal,

        "evidence": evidence,

        "evidence_groups": groups,

        "budget_check": budget,

        "reviews": {},

        "validated_reviews": {},

        "validation_errors": [],

        "conflicts": [],

        "escalation_reasons": [],

        "status": "evaluating",

        "release_ready": False,

        "final_verdict": None,

        "workflow_trace": trace(
            state, "prepare"
        )
    }


# ----------------------------------------
# Shared local CrewAI execution function
# ----------------------------------------

def run_local_review(
    agent,
    instructions,
    proposal,
    evidence
):

    task = create_task(
        agent,
        instructions,
        "agent_evidence"
    )

    crew = Crew(
        agents=[agent],

        tasks=[task],

        process=Process.sequential,

        verbose=False,

        memory=False
    )
    start = time.perf_counter()

    print(f"\n[AGENT] Starting {agent.role}", flush=True)

    crew.kickoff(
        inputs={
            "proposal": proposal,

            "agent_evidence": format_evidence(
                evidence
            )
        }
    )

    elapsed = time.perf_counter() - start

    print(
        f"[AGENT] {agent.role} completed "
        f"in {elapsed:.2f} seconds",
        flush=True
    )

    if task.output is None:

        raise RuntimeError(
            "Agent produced no output"
        )

    review = task.output.pydantic

    if review is None:

        review = AgentReview.model_validate_json(
            task.output.raw
        )

    return review


# ----------------------------------------
# Shared review validation function
# ----------------------------------------

def register_review(
    state,
    name,
    review,
    evidence
):

    reviews = dict(
        state.get("reviews", {})
    )

    validated = dict(
        state.get("validated_reviews", {})
    )

    errors = list(
        state.get("validation_errors", [])
    )

    review = resolve_citation_excerpts(review, evidence)
    reviews[name] = review.model_dump()

    citation_errors = validate_citations(
        review,
        evidence
    )

    if citation_errors:

        errors.extend([
            f"{name}: {error}"
            for error in citation_errors
        ])

        validated[name] = {
            "verdict": "needs_human_review",
            "validation_errors": citation_errors
        }

    else:

        validated[name] = review.model_dump()

    return {
        "reviews": reviews,

        "validated_reviews": validated,

        "validation_errors": errors,

        "workflow_trace": trace(state, name)
    }


def register_failure(state, name, error):

    errors = list(
        state.get("validation_errors", [])
    )

    validated = dict(
        state.get("validated_reviews", {})
    )

    errors.append(
        f"{name}: {type(error).__name__}"
    )

    validated[name] = {
        "verdict": "needs_human_review",

        "error": type(error).__name__
    }

    return {
        "validated_reviews": validated,

        "validation_errors": errors,

        "workflow_trace": trace(
            state, name + "_failed"
        )
    }


# ----------------------------------------
# NODE 2: Proposal Analyst
# ----------------------------------------

def proposal_node(state):

    name = "proposal_analyst"

    evidence = state["evidence_groups"][
        "proposal"
    ]

    try:

        review = run_local_review(
            create_proposal_analyst(),

            (
                "Evaluate project objectives, "
                "scope, completeness, deliverables "
                "and academic requirements. "
                "Mentor approval occurs later."
            ),

            state["proposal"],

            evidence
        )

        return register_review(
            state, name, review, evidence
        )

    except Exception as error:

        return register_failure(
            state, name, error
        )


# ----------------------------------------
# NODE 3: Remote Technical Reviewer
# ----------------------------------------

def technical_node(state):

    name = "technical_reviewer"

    evidence = state["evidence_groups"][
        "technical"
    ]

    try:

        review = request_technical_review(
            state["proposal"],
            evidence
        )

        return register_review(
            state, name, review, evidence
        )

    except Exception as error:

        return register_failure(
            state, name, error
        )


# ----------------------------------------
# NODE 4: Budget Reviewer
# ----------------------------------------

def budget_node(state):

    name = "budget_reviewer"

    evidence = state["evidence_groups"][
        "budget"
    ]

    budget_result = json.dumps(
        state["budget_check"]
    )

    instructions = (
        "Evaluate itemized costs and financial "
        "feasibility. Verify expenses against "
        "the retrieved cost catalogue. "
        "The following Python calculation "
        "is authoritative and must not be "
        "contradicted:\n{proposal}"
    )

    # Pass the verified budget as additional
    # evaluation context.

    proposal_with_budget = (
        state["proposal"]
        + "\n\nAuthoritative Python budget check:\n"
        + budget_result
    )

    # The proposal itself is already included
    # by create_task.

    instructions = (
        "Evaluate itemized costs, financial "
        "feasibility and cost justification. "
        "Use the authoritative Python budget "
        "check supplied alongside the proposal. "
        "Do not contradict its numeric results. "
        "Flag unknown costs and suggest "
        "policy-compliant alternatives."
    )

    try:

        review = run_local_review(
            create_budget_reviewer(),

            instructions,

            proposal_with_budget,

            evidence
        )

        return register_review(
            state, name, review, evidence
        )

    except Exception as error:

        return register_failure(
            state, name, error
        )


# ----------------------------------------
# NODE 5: Evaluation Coordinator
# ----------------------------------------

def coordinator_node(state):

    name = "evaluation_coordinator"

    evidence = state["evidence"]

    collaboration_context = (
        state["proposal"]

        + "\n\nValidated specialist reviews:\n"

        + json.dumps(
            state["validated_reviews"],
            ensure_ascii=False
        )

        + "\n\nAuthoritative Python budget check:\n"

        + json.dumps(
            state["budget_check"]
        )
    )

    try:

        review = run_local_review(
            create_evaluation_coordinator(),

            (
                "Compare all specialist reviews. "
                "Identify disagreements and propose "
                "evidence-supported alternatives. "
                "Preserve mandatory constraints. "
                "Do not copy earlier reviews blindly. "
                "Escalate missing evidence and "
                "unresolved conflicts. "
                "Suggested alternatives are not "
                "confirmed project revisions. "
                "Never claim human approval."
            ),

            collaboration_context,

            evidence
        )

        return register_review(
            state, name, review, evidence
        )

    except Exception as error:

        return register_failure(
            state, name, error
        )


# ----------------------------------------
# NODE 6: Validate and detect conflicts
# ----------------------------------------

def validation_node(state):

    result = detect_conflicts(state)

    result["workflow_trace"] = trace(
        state, "validation"
    )

    return result


# ----------------------------------------
# NODE 7A: Human escalation
# ----------------------------------------

def escalation_node(state):

    print(
        "\n[LANGGRAPH] Human escalation required"
    )

    return {
        "status": "pending_mentor_approval",

        "review_route": "escalation",

        "workflow_trace": trace(
            state, "escalation"
        )
    }


# ----------------------------------------
# NODE 7B: Standard mentor review
# ----------------------------------------

def standard_review_node(state):

    print(
        "\n[LANGGRAPH] Standard mentor review"
    )

    return {
        "status": "pending_mentor_approval",

        "review_route": "standard_review",

        "workflow_trace": trace(
            state, "standard_review"
        )
    }


# ----------------------------------------
# Build LangGraph workflow
# ----------------------------------------

def build_graph(checkpointer=None):

    builder = StateGraph(EvaluationState)

    builder.add_node(
        "prepare", prepare_node
    )

    builder.add_node(
        "proposal_analyst", proposal_node
    )

    builder.add_node(
        "technical_reviewer", technical_node
    )

    builder.add_node(
        "budget_reviewer", budget_node
    )

    builder.add_node(
        "evaluation_coordinator",
        coordinator_node
    )

    builder.add_node(
        "validation", validation_node
    )

    builder.add_node(
        "escalation", escalation_node
    )

    builder.add_node(
        "standard_review",
        standard_review_node
    )

    builder.add_edge(
        START, "prepare"
    )

    builder.add_edge(
        "prepare", "proposal_analyst"
    )

    builder.add_edge(
        "proposal_analyst",
        "technical_reviewer"
    )

    builder.add_edge(
        "technical_reviewer",
        "budget_reviewer"
    )

    builder.add_edge(
        "budget_reviewer",
        "evaluation_coordinator"
    )

    builder.add_edge(
        "evaluation_coordinator",
        "validation"
    )

    builder.add_conditional_edges(
        "validation",

        route_after_validation,

        {
            "escalation": "escalation",

            "standard_review": "standard_review"
        }
    )

    if checkpointer is not None:

        builder.add_node(
            "mentor_approval",
            approval_node
        )

        builder.add_node(
            "revision",
            revision_node
        )

        builder.add_edge(
            "escalation",
            "mentor_approval"
        )

        builder.add_edge(
            "standard_review",
            "mentor_approval"
        )

        builder.add_conditional_edges(
            "mentor_approval",

            route_after_approval,

            {
                "revision": "revision",
                "finish": END
            }
        )

        builder.add_edge(
            "revision",
            "prepare"
        )

    else:

        builder.add_edge(
            "escalation", END
        )

        builder.add_edge(
            "standard_review", END
        )

    return builder.compile(
        checkpointer=checkpointer
    )

    return builder.compile()


# ----------------------------------------
# Execute workflow
# ----------------------------------------

def run_workflow(proposal_file):

    graph = build_graph()

    result = graph.invoke({
        "proposal_file": str(proposal_file)
    })

    return result


# ----------------------------------------
# Command-line execution
# ----------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("proposal")

    args = parser.parse_args()

    result = run_workflow(args.proposal)

    print("\n" + "=" * 60)

    print("LANGGRAPH EVALUATION REPORT")

    print("=" * 60)

    print(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        )
    )

    output_dir = Path("logs")

    output_dir.mkdir(exist_ok=True)

    output_file = (
        output_dir
        / (
            Path(args.proposal).stem
            + "_langgraph.json"
        )
    )

    output_file.write_text(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print(f"\nReport saved to: {output_file}")