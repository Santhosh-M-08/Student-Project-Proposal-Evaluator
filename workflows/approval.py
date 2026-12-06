import argparse
import json
import uuid

from pathlib import Path

from langgraph.checkpoint.sqlite import (
    SqliteSaver
)
from email_validator import validate_email, EmailNotValidError

from langgraph.types import Command

from config import BASE_DIR

from workflows.graph import build_graph

from workflows.human_review import (
    validate_decision
)


DB_PATH = (
    BASE_DIR / "database" / "checkpoints.sqlite3"
)

LOG_DIR = BASE_DIR / "logs"


def get_config(thread_id):

    return {
        "configurable": {
            "thread_id": str(thread_id)
        }
    }


def validate_pdf(proposal_file):

    path = Path(proposal_file).resolve()

    if (
        not path.is_file()
        or path.suffix.lower() != ".pdf"
    ):
        raise ValueError(
            "A valid PDF file is required"
        )

    return str(path)


def start_evaluation(
    proposal_file,
    student_name="",
    student_email=""
):

    # Validate student details
    student_name = student_name.strip()
    student_email = student_email.strip()

    if student_name or student_email:

        if not student_name:
            raise ValueError("Student name is required.")

        try:
            student_email = validate_email(
                student_email,
                check_deliverability=False
            ).normalized

        except EmailNotValidError as error:
            raise ValueError(str(error)) from error

    # Validate proposal PDF
    proposal_file = validate_pdf(proposal_file)

    # Generate evaluation ID
    thread_id = str(uuid.uuid4())

    print("\nEvaluation ID:", thread_id)

    # Create database directory
    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Initialize persistent workflow
    with SqliteSaver.from_conn_string(
        str(DB_PATH)
    ) as checkpointer:

        graph = build_graph(checkpointer)

        config = get_config(thread_id)

        graph.invoke(
            {
                "proposal_file": proposal_file,
                "student_name": student_name,
                "student_email": student_email,
                "revision_number": 1,
                "decision_history": [],
                "release_ready": False
            },
            config=config
        )

        state = dict(
            graph.get_state(config).values
        )

    return thread_id, state


def get_evaluation(thread_id):

    with SqliteSaver.from_conn_string(
        str(DB_PATH)
    ) as checkpointer:

        graph = build_graph(checkpointer)

        snapshot = graph.get_state(
            get_config(thread_id)
        )

        if not snapshot.values:

            raise ValueError(
                "Evaluation ID not found"
            )

        return dict(snapshot.values)


def submit_decision(
    thread_id,
    action,
    mentor,
    comments,
    final_verdict=None
):

    with SqliteSaver.from_conn_string(
        str(DB_PATH)
    ) as checkpointer:

        graph = build_graph(checkpointer)

        config = get_config(thread_id)

        snapshot = graph.get_state(config)

        if "mentor_approval" not in snapshot.next:

            raise ValueError(
                "Evaluation is not waiting "
                "for mentor approval"
            )

        decision = {
            "action": action,
            "mentor": mentor,
            "comments": comments,
            "final_verdict": final_verdict
        }

        validate_decision(
            snapshot.values,
            decision
        )

        graph.invoke(
            Command(resume=decision),
            config=config
        )

        return dict(
            graph.get_state(config).values
        )


def submit_revision(
    thread_id,
    proposal_file
):

    proposal_file = validate_pdf(
        proposal_file
    )

    with SqliteSaver.from_conn_string(
        str(DB_PATH)
    ) as checkpointer:

        graph = build_graph(checkpointer)

        config = get_config(thread_id)

        snapshot = graph.get_state(config)

        if "revision" not in snapshot.next:

            raise ValueError(
                "Evaluation is not waiting "
                "for a revised proposal"
            )

        graph.invoke(
            Command(
                resume={
                    "proposal_file": proposal_file
                }
            ),
            config=config
        )

        return dict(
            graph.get_state(config).values
        )


def display_result(thread_id, state):

    print("\n" + "=" * 60)

    print("EVALUATION STATUS")

    print("=" * 60)

    print("Evaluation ID:", thread_id)

    print(
        "Proposal:",
        Path(state["proposal_file"]).name
    )

    print(
        "Revision:",
        state.get("revision_number", 1)
    )

    print("Status:", state.get("status"))

    print(
        "Draft verdict:",
        state.get("draft_verdict")
    )

    print(
        "Final verdict:",
        state.get("final_verdict")
    )

    print(
        "Mentor:",
        state.get("mentor_name", "")
    )

    print(
        "Decision:",
        state.get("mentor_decision", "")
    )

    print(
        "Comments:",
        state.get("mentor_comments", "")
    )

    print(
        "Release ready:",
        state.get("release_ready", False)
    )

    print("\nBudget check:")

    print(state.get("budget_check", {}))

    print("\nValidation errors:")

    for error in state.get(
        "validation_errors", []
    ):
        print("-", error)

    print("\nEscalation reasons:")

    for reason in state.get(
        "escalation_reasons", []
    ):
        print("-", reason)

    LOG_DIR.mkdir(exist_ok=True)

    report_file = (
        LOG_DIR / f"evaluation_{thread_id}.json"
    )

    report = {
        "evaluation_id": thread_id,
        **state
    }

    report_file.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\nReport saved:", report_file)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    commands = parser.add_subparsers(
        dest="command",
        required=True
    )

    start = commands.add_parser("start")

    start.add_argument("proposal")

    show = commands.add_parser("show")

    show.add_argument(
        "thread_id", type=uuid.UUID
    )

    decide = commands.add_parser("decide")

    decide.add_argument(
        "thread_id", type=uuid.UUID
    )

    decide.add_argument(
        "action",

        choices=[
            "approve",
            "reject",
            "revise"
        ]
    )

    decide.add_argument(
        "--mentor", required=True
    )

    decide.add_argument(
        "--comments", required=True
    )

    decide.add_argument(
        "--final-verdict",

        choices=[
            "revision_required",
            "not_recommended"
        ]
    )

    revise = commands.add_parser("revise")

    revise.add_argument(
        "thread_id", type=uuid.UUID
    )

    revise.add_argument("proposal")

    args = parser.parse_args()

    try:

        if args.command == "start":

            thread_id, state = start_evaluation(
                args.proposal
            )

        elif args.command == "show":

            thread_id = str(args.thread_id)

            state = get_evaluation(thread_id)

        elif args.command == "decide":

            thread_id = str(args.thread_id)

            state = submit_decision(
                thread_id,

                args.action,

                args.mentor,

                args.comments,

                args.final_verdict
            )

        elif args.command == "revise":

            thread_id = str(args.thread_id)

            state = submit_revision(
                thread_id,

                args.proposal
            )

        display_result(thread_id, state)

    except ValueError as error:

        parser.exit(
            1,
            f"\nError: {error}\n"
        )