import json
import uuid

from pathlib import Path

import streamlit as st

from config import (
    BASE_DIR,
    SAMPLE_PROPOSALS_DIR
)

from workflows.approval import (
    start_evaluation,
    get_evaluation,
    submit_decision,
    submit_revision
)


st.set_page_config(
    page_title="Student Project Proposal Evaluator",
    page_icon="🎓",
    layout="wide"
)


LOG_DIR = BASE_DIR / "logs"
UPLOAD_DIR = LOG_DIR / "uploads"

LOG_DIR.mkdir(exist_ok=True)

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)


AGENT_NAMES = {
    "proposal_analyst": "Proposal Analyst",
    "technical_reviewer": "Technical Reviewer (A2A)",
    "budget_reviewer": "Budget Reviewer",
    "evaluation_coordinator": "Evaluation Coordinator"
}


# ==========================================
# Utility functions
# ==========================================

def readable(value):

    if value is None:
        return "Not assigned"

    return str(value).replace("_", " ").title()


def currency(value):

    if value is None:
        return "Unknown"

    return f"₹{value:,}"


def save_report(thread_id, state):

    report = {
        "evaluation_id": thread_id,
        **state
    }

    path = LOG_DIR / f"evaluation_{thread_id}.json"

    path.write_text(
        json.dumps(
            report,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )


def save_uploaded_pdf(uploaded_file):

    content = uploaded_file.getvalue()

    if len(content) > 10 * 1024 * 1024:
        raise ValueError(
            "PDF must be smaller than 10 MB."
        )

    if not content.startswith(b"%PDF-"):
        raise ValueError(
            "The uploaded file is not a valid PDF."
        )

    folder = UPLOAD_DIR / str(uuid.uuid4())

    folder.mkdir(parents=True, exist_ok=True)

    filename = Path(
        uploaded_file.name
    ).name

    path = folder / filename

    path.write_bytes(content)

    return str(path)


def load_history():

    history = []

    for path in LOG_DIR.glob("evaluation_*.json"):

        try:

            report = json.loads(
                path.read_text(encoding="utf-8")
            )

            thread_id = str(
                uuid.UUID(report["evaluation_id"])
            )

            # SQLite is the authoritative state.
            state = get_evaluation(thread_id)

            history.append({
                "evaluation_id": thread_id,
                **state
            })

        except Exception:
            continue

    return history


def display_items(items):

    if not items:
        st.caption("None reported.")
        return

    for item in items:
        st.write("•", item)


def display_status(status):

    message = readable(status)

    if status == "approved":
        st.success(message)

    elif status == "rejected":
        st.error(message)

    elif status in [
        "pending_mentor_approval",
        "revision_requested"
    ]:
        st.warning(message)

    else:
        st.info(message)


# ==========================================
# Dashboard header
# ==========================================

st.title("🎓 Student Project Proposal Evaluator")

st.caption(
    "Multi-Agent Evaluation System powered by "
    "CrewAI, LangGraph, A2A and RAG"
)

st.sidebar.title("Project Evaluator")

page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "New Evaluation",
        "Evaluation History",
        "Knowledge Base"
    ]
)

st.sidebar.divider()

st.sidebar.caption("System components")

st.sidebar.write("CrewAI — Agent intelligence")
st.sidebar.write("LangGraph — Workflow orchestration")
st.sidebar.write("A2A — Remote specialist")
st.sidebar.write("ChromaDB — Knowledge retrieval")
st.sidebar.write("SQLite — Workflow persistence")

st.sidebar.divider()

st.sidebar.caption(
    "Local demonstration environment"
)


# ==========================================
# Dashboard
# ==========================================

if page == "Dashboard":

    history = load_history()

    pending = sum(
        item.get("status") == "pending_mentor_approval"
        for item in history
    )

    approved = sum(
        item.get("status") == "approved"
        for item in history
    )

    rejected = sum(
        item.get("status") == "rejected"
        for item in history
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Evaluations", len(history))
    c2.metric("Pending Review", pending)
    c3.metric("Approved Reports", approved)
    c4.metric("Rejected Reports", rejected)

    st.divider()

    st.subheader("Evaluation workflow")

    st.code(
        """
Student Proposal
       ↓
RAG Evidence Retrieval
       ↓
Proposal Analyst
       ↓
Technical Reviewer (A2A)
       ↓
Budget Reviewer
       ↓
Evaluation Coordinator
       ↓
Conflict Detection
       ↓
Human Mentor Review
       ↓
Approved Evaluation Report
        """,
        language=None
    )

    st.subheader("Recent evaluations")

    if history:

        rows = []

        for item in history:

            rows.append({
                "Proposal": Path(
                    item["proposal_file"]
                ).name,

                "Status": readable(
                    item.get("status")
                ),

                "Draft Verdict": readable(
                    item.get("draft_verdict")
                ),

                "Final Verdict": readable(
                    item.get("final_verdict")
                ),

                "Release Ready": item.get(
                    "release_ready", False
                )
            })

        st.dataframe(
            rows,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No evaluations available yet.")


# ==========================================
# New evaluation
# ==========================================

elif page == "New Evaluation":

    st.header("Submit a project proposal")
    student_name = st.text_input(
        "Student Name",
        placeholder="Enter your full name"
    )

    student_email = st.text_input(
        "Student Email",
        placeholder="student@example.com"
    )

    st.caption(
        "The mentor-approved evaluation report "
        "will be sent to this email address."
    )
    source = st.radio(
        "Proposal source",
        [
            "Upload PDF",
            "Use sample proposal"
        ],
        horizontal=True
    )

    uploaded_file = None
    selected_sample = None

    if source == "Upload PDF":

        uploaded_file = st.file_uploader(
            "Upload student project proposal",
            type=["pdf"]
        )

    else:

        samples = sorted(
            SAMPLE_PROPOSALS_DIR.glob("*.pdf")
        )

        if samples:

            selected_sample = st.selectbox(
                "Select sample proposal",
                samples,
                format_func=lambda p: p.name
            )

        else:

            st.warning(
                "No sample proposals found."
            )

    st.info(
        "Evaluation runs four agents and may take "
        "several minutes with a local LLM. "
        "Keep the A2A specialist server running."
    )

    if st.button(
        "Evaluate Proposal",
        type="primary"
    ):

        try:

            if source == "Upload PDF":

                if uploaded_file is None:

                    raise ValueError(
                        "Please upload a proposal."
                    )

                proposal_path = save_uploaded_pdf(
                    uploaded_file
                )

            else:

                if selected_sample is None:

                    raise ValueError(
                        "Select a sample proposal."
                    )

                proposal_path = str(selected_sample)

            with st.spinner(
                "Agents are evaluating the proposal..."
            ):

                if not student_name.strip():
                    raise ValueError("Enter the student name.")

                if not student_email.strip():
                    raise ValueError("Enter the student email.")

                thread_id, state = start_evaluation(
                    proposal_path,
                    student_name=student_name,
                    student_email=student_email
                )

                save_report(thread_id, state)

                st.session_state[
                    "latest_evaluation"
                ] = thread_id

            st.success("Evaluation completed.")

            st.write("Evaluation ID:")

            st.code(thread_id)

            st.write(
                "Draft verdict:",
                readable(state.get("draft_verdict"))
            )

            st.write(
                "Review status:",
                readable(state.get("status"))
            )

            st.info(
                "Open Evaluation History to inspect "
                "the report and submit a mentor decision."
            )

        except Exception as error:

            st.error(str(error))

    if st.session_state.get("latest_evaluation"):

        st.caption("Latest evaluation ID")

        st.code(
            st.session_state["latest_evaluation"]
        )


# ==========================================
# Evaluation history
# ==========================================

elif page == "Evaluation History":

    st.header("Evaluation History")

    history = load_history()

    if not history:

        st.info("No saved evaluations found.")
        st.stop()

    evaluations = {
        item["evaluation_id"]: item
        for item in history
    }

    ids = list(evaluations.keys())

    latest = st.session_state.get(
        "latest_evaluation"
    )

    default_index = (
        ids.index(latest)
        if latest in ids
        else 0
    )

    selected_id = st.selectbox(
        "Select evaluation",
        ids,
        index=default_index,

        format_func=lambda value: (
            Path(
                evaluations[value]["proposal_file"]
            ).name

            + " | "

            + readable(
                evaluations[value].get("status")
            )

            + " | "

            + value[:8]
        )
    )

    try:

        state = get_evaluation(selected_id)

    except Exception as error:

        st.error(str(error))
        st.stop()

    st.subheader(
        Path(state["proposal_file"]).name
    )

    st.caption(
        f"Evaluation ID: {selected_id}"
    )

    display_status(state.get("status"))

    overview, reviews_tab, evidence_tab, conflict_tab, mentor_tab = st.tabs([
        "Overview",
        "Agent Reviews",
        "RAG Evidence",
        "Conflicts",
        "Mentor Review"
    ])


    # ======================================
    # Overview
    # ======================================

    with overview:

        budget = state.get(
            "budget_check", {}
        )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Budget Limit",
            currency(budget.get("budget_limit"))
        )

        c2.metric(
            "Requested Budget",
            currency(budget.get("requested_budget"))
        )

        c3.metric(
            "Excess Amount",
            currency(budget.get("excess_amount"))
        )

        budget_status = budget.get("status")

        if budget_status == "within_limit":

            st.success(
                "Declared budget is within the limit."
            )

        elif budget_status == "over_budget":

            st.error(
                "Proposal exceeds the budget ceiling."
            )

        else:

            st.warning(
                "Budget compliance could not be verified."
            )

        limit = budget.get("budget_limit")
        requested = budget.get("requested_budget")

        if limit and requested is not None:

            ratio = requested / limit

            st.progress(
                min(max(ratio, 0.0), 1.0)
            )

            st.caption(
                f"Budget utilization: {ratio * 100:.1f}%"
            )

        st.divider()

        st.write(
            "**Draft verdict:**",
            readable(state.get("draft_verdict"))
        )

        st.write(
            "**Final verdict:**",
            readable(state.get("final_verdict"))
        )

        st.write(
            "**Review route:**",
            readable(state.get("review_route"))
        )

        st.write(
            "**Revision:**",
            state.get("revision_number", 1)
        )

        st.write(
            "**Release ready:**",
            state.get("release_ready", False)
        )

        st.subheader("Workflow execution")

        st.code(
            " → ".join(
                state.get("workflow_trace", [])
            ),
            language=None
        )

        with st.expander("Original proposal text"):

            st.text(
                state.get("proposal", "")
            )


    # ======================================
    # Agent reviews
    # ======================================

    with reviews_tab:

        st.subheader("Individual agent assessments")

        if state.get("validation_errors"):

            st.warning(
                "Some draft reviews failed validation. "
                "Check the Conflicts tab before relying "
                "on these findings."
            )

        reviews = state.get("reviews", {})

        evidence_map = {
            item["evidence_id"]: item
            for item in state.get("evidence", [])
        }

        for agent_name, agent_label in AGENT_NAMES.items():

            review = reviews.get(agent_name)

            with st.expander(
                agent_label,
                expanded=True
            ):

                if not review:

                    st.error("Agent review unavailable.")
                    continue

                st.write(
                    "**Verdict:**",
                    readable(review.get("verdict"))
                )

                st.write(
                    review.get("summary", "")
                )

                st.markdown("#### Findings")

                for finding in review.get(
                    "findings", []
                ):

                    st.write(finding["claim"])

                    evidence_id = finding.get(
                        "evidence_id"
                    )

                    evidence = evidence_map.get(
                        evidence_id
                    )

                    if evidence:

                        st.caption(
                            f"{evidence_id} — "
                            f"{evidence['source']}, "
                            f"Page {evidence['page']}"
                        )

                    else:

                        st.error(
                            "Invalid evidence reference."
                        )

                    st.text(
                        finding.get("quote", "")
                    )

                st.markdown("#### Missing information")

                display_items(
                    review.get(
                        "missing_information", []
                    )
                )

                st.markdown("#### Recommendations")

                display_items(
                    review.get("recommendations", [])
                )

                st.markdown("#### Conflicts")

                display_items(
                    review.get("conflicts", [])
                )


    # ======================================
    # RAG evidence
    # ======================================

    with evidence_tab:

        evidence = state.get("evidence", [])

        st.subheader("Retrieved policy evidence")

        st.metric(
            "Retrieved Passages",
            len(evidence)
        )

        for item in evidence:

            label = (
                f"{item['evidence_id']} | "
                f"{item['source']} | "
                f"Page {item['page']}"
            )

            with st.expander(label):

                st.write(
                    "**Source:**",
                    item["source"]
                )

                st.write(
                    "**Page:**",
                    item["page"]
                )

                st.write(
                    "**Similarity:**",
                    item.get("similarity")
                )

                st.text(item["text"])


    # ======================================
    # Conflicts
    # ======================================

    with conflict_tab:

        st.subheader("Conflict detection")

        conflicts = state.get("conflicts", [])

        if conflicts:

            for conflict in conflicts:

                st.warning(conflict)

        else:

            st.success("No conflicts detected.")

        st.subheader("Citation validation")

        errors = state.get(
            "validation_errors", []
        )

        if errors:

            for error in errors:

                st.error(error)

        else:

            st.success(
                "No recorded validation errors."
            )

        st.subheader("Human escalation reasons")

        display_items(
            state.get("escalation_reasons", [])
        )


    # ======================================
    # Mentor review
    # ======================================

    with mentor_tab:

        st.subheader("Human-in-the-loop approval")

        status = state.get("status")

        st.caption(
            "Demo mentor identity — authentication "
            "will be added in the final project."
        )

        if status == "pending_mentor_approval":

            actions = [
                "approve",
                "reject",
                "revise"
            ]

            if state.get("validation_errors"):

                actions.remove("approve")

                st.error(
                    "Approval is blocked because "
                    "validation errors exist."
                )

            action = st.radio(
                "Mentor decision",
                actions,

                format_func=readable,

                key=f"action_{selected_id}"
            )

            with st.form(
                f"mentor_form_{selected_id}"
            ):

                mentor = st.text_input(
                    "Mentor name"
                )

                comments = st.text_area(
                    "Review comments"
                )

                final_verdict = None

                if (
                    action == "approve"
                    and state.get("review_route")
                    == "escalation"
                ):

                    final_verdict = st.selectbox(
                        "Final evaluation verdict",
                        [
                            "revision_required",
                            "not_recommended"
                        ],

                        format_func=readable
                    )

                    st.warning(
                        "Approving this report does "
                        "not approve the project."
                    )

                submitted = st.form_submit_button(
                    "Submit Mentor Decision"
                )

                if submitted:

                    try:

                        updated_state = submit_decision(
                            selected_id,
                            action,
                            mentor,
                            comments,
                            final_verdict
                        )

                        save_report(
                            selected_id,
                            updated_state
                        )

                        st.rerun()

                    except Exception as error:

                        st.error(str(error))


        elif status == "revision_requested":

            st.warning(
                "The mentor requested a revised proposal."
            )

            st.write(
                state.get("mentor_comments", "")
            )

            revised_file = st.file_uploader(
                "Upload revised proposal",
                type=["pdf"],
                key=f"revision_{selected_id}"
            )

            if st.button("Evaluate Revised Proposal"):

                try:

                    if revised_file is None:

                        raise ValueError(
                            "Upload the revised PDF."
                        )

                    path = save_uploaded_pdf(
                        revised_file
                    )

                    with st.spinner(
                        "Evaluating revised proposal..."
                    ):

                        updated_state = submit_revision(
                            selected_id,
                            path
                        )

                        save_report(
                            selected_id,
                            updated_state
                        )

                    st.rerun()

                except Exception as error:

                    st.error(str(error))


        elif status == "approved":

            st.success(
                "Evaluation approved for release."
            )

            st.write(
                "**Mentor:**",
                state.get("mentor_name")
            )

            st.write(
                "**Comments:**",
                state.get("mentor_comments")
            )

            st.write(
                "**Final verdict:**",
                readable(
                    state.get("final_verdict")
                )
            )

            st.write(
                "**Approved at:**",
                state.get("decision_timestamp")
            )

            st.info(
                "Email delivery will be connected "
                "through n8n in Phase 9."
            )


        elif status == "rejected":

            st.error("Evaluation rejected.")

            st.write(
                "**Mentor:**",
                state.get("mentor_name")
            )

            st.write(
                "**Reason:**",
                state.get("mentor_comments")
            )

        st.divider()

        st.subheader("Decision history")

        history_records = state.get(
            "decision_history", []
        )

        if history_records:

            st.dataframe(
                history_records,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.caption("No decisions recorded.")


        st.download_button(
            "Download Evaluation Record (JSON)",

            data=json.dumps(
                {
                    "evaluation_id": selected_id,
                    **state
                },

                indent=4,
                ensure_ascii=False
            ),

            file_name=(
                f"evaluation_{selected_id}.json"
            ),

            mime="application/json"
        )


# ==========================================
# Knowledge base
# ==========================================

elif page == "Knowledge Base":

    st.header("RAG Knowledge Base")

    st.caption(
        "Fictional departmental documents "
        "for academic demonstration."
    )

    documents = sorted(
        (BASE_DIR / "documents").glob("*.pdf")
    )

    st.metric(
        "Available Policy Documents",
        len(documents)
    )

    for document in documents:

        with st.expander(document.name):

            st.download_button(
                "Download PDF",

                data=document.read_bytes(),

                file_name=document.name,

                mime="application/pdf",

                key=f"download_{document.name}"
            )