import json
import uuid

from html import escape
from pathlib import Path
from time import monotonic

import streamlit as st
from workflows.report_delivery import dispatch_mentor_decision
from workflows.mentor_auth import LoginThrottle, SESSION_SECONDS, load_account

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
    page_icon=":material/fact_check:",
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

    for path in sorted(LOG_DIR.glob("evaluation_*.json"), key=lambda entry: entry.stat().st_mtime):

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
# Workspace navigation
# ==========================================

st.markdown(
    "<style>" + (BASE_DIR / ".streamlit" / "workspace.css").read_text(encoding="utf-8") + "</style>",
    unsafe_allow_html=True,
)


def page_heading(section, title, description):
    st.markdown(
        f'<header class="pe-page"><div class="pe-kicker">{escape(section)}</div>'
        f'<h1>{escape(title)}</h1><p>{escape(description)}</p></header>',
        unsafe_allow_html=True,
    )


STATUS_STYLES = {
    "approved": ("approved", "\u2713"),
    "pending_mentor_approval": ("pending", "\u25F7"),
    "revision_requested": ("revision", "\u21BB"),
    "revision_required": ("revision", "\u21BB"),
    "rejected": ("rejected", "\u00D7"),
    "email": ("email", "\u2709"),
}


def status_pill(text, status):
    kind, icon = STATUS_STYLES[status]
    return (
        f'<span class="pe-pill pe-{kind}"><i aria-hidden="true">{icon}</i>'
        f'{escape(str(text))}</span>'
    )


def summary_cards(cards, layout="pe-grid"):
    tiles = []
    for label, value, accent, *status in cards:
        content = (
            status_pill(value, status[0]) if status and status[0] in STATUS_STYLES
            else f"<strong>{escape(str(value))}</strong>"
        )
        tiles.append(
            f'<div class="pe-card" style="--accent:{accent}"><span>{escape(label)}</span>'
            f'{content}</div>'
        )
    st.markdown(f'<div class="{layout}">{"".join(tiles)}</div>', unsafe_allow_html=True)


@st.cache_resource
def mentor_throttle():
    return LoginThrottle()


def signed_in_mentor():
    session = st.session_state.get("mentor_login")
    if not session:
        return None
    account = load_account()
    if account and account.version == session[0] and monotonic() < session[1]:
        return account.username
    sign_out_mentor()
    return None


def sign_out_mentor():
    st.session_state.pop("mentor_login", None)
    st.session_state.pop("report_delivery_attempt", None)


def open_page(destination):
    st.session_state["workspace_page"] = destination


st.sidebar.markdown(
    '<div class="pe-brand"><span class="pe-brand-icon" aria-hidden="true">PE</span>'
    '<div>Proposal Evaluator<small>Academic review workspace</small></div></div>',
    unsafe_allow_html=True,
)
page = st.sidebar.radio(
    "Workspace",
    ["Dashboard", "New Evaluation", "Evaluation History", "Knowledge Base", "Mentor Login"],
    key="workspace_page",
)

mentor_identity = signed_in_mentor()
if mentor_identity:
    st.sidebar.caption("Mentor signed in")
    st.sidebar.button("Sign out", key="sidebar_mentor_logout", on_click=sign_out_mentor)

with st.sidebar.expander("How the system works"):
    st.caption("CrewAI agents analyze proposals. LangGraph coordinates review, ChromaDB retrieves policies, and A2A calls a remote specialist. SQLite saves decisions; n8n handles email.")
st.sidebar.markdown(
    '<div class="pe-sidebar-note"><strong><span class="pe-sidebar-dot" aria-hidden="true"></span>'
    'Local demo</strong>Mentor sign-in required for review.</div>',
    unsafe_allow_html=True,
)


# ==========================================
# Dashboard
# ==========================================

if page == "Dashboard":

    st.markdown(
        """
        <header class="pe-hero">
          <div><div class="pe-kicker">Student proposal review</div>
          <h1>Project Proposal Evaluator</h1>
          <p>Submit a proposal, review the evidence behind the assessment, and record a mentor decision.</p></div>
          <ol class="pe-flow" aria-label="Review process">
            <li><span>01</span> Submit a PDF</li>
            <li><span>02</span> Check policies and agent findings</li>
            <li><span>03</span> Record mentor decision</li>
            <li><span>04</span> Notify the student</li>
          </ol>
        </header>
        """,
        unsafe_allow_html=True,
    )

    with st.container(horizontal=True, gap="small"):
        st.button("New evaluation", type="primary", on_click=open_page, args=("New Evaluation",))
        st.button("Review evaluations", on_click=open_page, args=("Evaluation History",))

    if not mentor_identity:
        st.info("Sign in as a mentor to see evaluation counts and recent proposals.")
        st.stop()
    history = load_history()
    counts = {status: sum(item.get("status") == status for item in history) for status in (
        "pending_mentor_approval", "approved", "revision_requested", "rejected"
    )}
    st.subheader("Review at a glance")
    summary_cards([
        ("All evaluations", len(history), "#06b6d4"),
        ("Awaiting mentor", counts["pending_mentor_approval"], "#b45309"),
        ("Approved for release", counts["approved"], "#15803d"),
        ("Revision requested", counts["revision_requested"], "#c2410c"),
        ("Rejected", counts["rejected"], "#b91c1c"),
    ])

    st.subheader("Recent evaluations")

    if history:

        rows = []

        for item in reversed(history[-10:]):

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

    page_heading("New evaluation", "Submit a project proposal", "Add the student details and a PDF. You can use a sample proposal for a quick demo.")
    student_col, email_col = st.columns(2)
    student_name = student_col.text_input(
        "Student Name",
        placeholder="Enter your full name"
    )

    student_email = email_col.text_input(
        "Student Email",
        placeholder="student@example.com"
    )

    st.caption(
        "Mentor decision emails go to this address. Only approved reports are released."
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
                "AI evaluation in progress..."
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

elif page == "Mentor Login":
    page_heading("Mentor access", "Mentor login", "Sign in to view saved evaluations and record mentor decisions.")
    if mentor_identity:
        st.success(f"Signed in as {mentor_identity}.")
        st.button("Open evaluation history", type="primary", on_click=open_page, args=("Evaluation History",))
        st.button("Sign out", on_click=sign_out_mentor)
    else:
        account = load_account()
        if account is None:
            st.info("A mentor account has not been configured. Ask the person running the evaluator to set one up.")
        else:
            with st.form("mentor_login_form", clear_on_submit=True):
                username = st.text_input("Mentor username", max_chars=64)
                password = st.text_input("Password", type="password", max_chars=512)
                submitted = st.form_submit_button("Sign in", type="primary")
            if submitted:
                result = mentor_throttle().attempt(account, username, password)
                if result == "ok":
                    st.session_state["mentor_login"] = (account.version, monotonic() + SESSION_SECONDS)
                    st.rerun()
                elif result == "wait":
                    st.error("Too many attempts. Wait 30 seconds and try again.")
                else:
                    st.error("Username or password is incorrect.")


elif page == "Evaluation History":

    page_heading("Evaluation history", "Review evaluations", "Find a proposal and inspect its evidence, recommendation, and mentor decision.")

    if not mentor_identity:
        st.info("Mentor sign-in is required to see saved evaluations.")
        st.button("Go to Mentor Login", type="primary", on_click=open_page, args=("Mentor Login",))
        st.stop()

    history = load_history()

    if not history:

        st.info("No saved evaluations found.")
        st.stop()

    evaluations = {
        item["evaluation_id"]: item
        for item in history
    }

    ids = list(reversed(evaluations))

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

    status = state.get("status")
    status_labels = {
        "approved": "Approved for release",
        "pending_mentor_approval": "Awaiting mentor",
        "revision_requested": "Revision requested",
        "rejected": "Rejected",
    }
    recommendation = state.get("final_verdict") or state.get("draft_verdict")
    summary_cards([
        ("Review status", status_labels.get(status, readable(status)), "#06b6d4", status),
        ("Proposal recommendation", readable(recommendation), "#06b6d4", recommendation),
        ("Full report release", "Ready" if state.get("release_ready") else "Not released", "#06b6d4"),
    ], layout="pe-review")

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
            "**Final proposal recommendation:**",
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

        st.subheader("Mentor decision")

        status = state.get("status")

        st.caption(
            "Approve releases the report. Revise and Reject send decision notices only when automatic email is enabled."
        )

        attempt = st.session_state.get("report_delivery_attempt")
        if attempt and attempt[:2] == (selected_id, state.get("decision_timestamp")):
            if attempt[2] == "submitted":
                st.markdown(status_pill("Email submitted to mail server", "email"), unsafe_allow_html=True)
            elif attempt[2] == "manual":
                st.info("Automatic email is disabled.")
            elif attempt[2] == "no_recipient":
                st.warning("No student email is saved for this evaluation.")
            else:
                st.warning("Email not confirmed. Check n8n Executions before retrying.")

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

                st.caption(f"Decision recorded as: {mentor_identity}")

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
                    "Submit mentor decision", type="primary"
                )

                if submitted:

                    try:

                        mentor = signed_in_mentor()
                        if mentor is None:
                            raise ValueError("Your session expired. Sign in again before submitting.")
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

                        st.session_state["report_delivery_attempt"] = (
                            selected_id,
                            updated_state.get("decision_timestamp"),
                            dispatch_mentor_decision(selected_id, updated_state),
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

                    if signed_in_mentor() is None:
                        raise ValueError("Your session expired. Sign in again before uploading a revision.")
                    path = save_uploaded_pdf(
                        revised_file
                    )

                    with st.spinner(
                        "AI evaluation in progress..."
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
                "**Final proposal recommendation:**",
                readable(
                    state.get("final_verdict")
                )
            )

            st.write(
                "**Approved at:**",
                state.get("decision_timestamp")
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

    page_heading("Knowledge base", "Policy library", "Browse the reference documents the evaluator can cite.")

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