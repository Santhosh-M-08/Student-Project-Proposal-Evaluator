"""Optional local n8n dispatch after a mentor decision."""
import json
import os
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def dispatch_mentor_decision(evaluation_id, state):
    """Return delivery status without changing the saved decision or retrying SMTP."""
    decision = state.get("mentor_decision")
    status = {"approve": "approved", "revise": "revision_requested", "reject": "rejected"}
    decided_at = state.get("decision_timestamp")
    if decision not in status or state.get("status") != status[decision] or not decided_at:
        return "invalid_decision"
    if decision == "approve" and (
        state.get("release_ready") is not True or state.get("validation_errors")
    ):
        return "invalid_decision"
    if decision != "approve" and state.get("release_ready") is not False:
        return "invalid_decision"

    endpoint = os.getenv("REPORT_DELIVERY_WEBHOOK_URL", "").strip()
    if not endpoint:
        return "manual"
    if not state.get("student_email"):
        return "no_recipient"

    try:
        url = urlsplit(endpoint)
        if (
            url.scheme != "http"
            or url.hostname not in {"localhost", "127.0.0.1", "host.docker.internal"}
            or url.port != 5678
            or url.username or url.password or url.query or url.fragment
            or not url.path.startswith("/webhook/")
        ):
            return "unconfirmed"
        report_id = str(UUID(str(evaluation_id)))
        request = Request(
            endpoint,
            data=json.dumps({
                "evaluation_id": report_id, "decision": decision, "decided_at": decided_at,
            }).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=20) as result:
            receipt = json.loads(result.read(8192))
        if (
            isinstance(receipt, dict)
            and receipt.get("evaluation_id") == report_id
            and receipt.get("status") == "smtp_submission_completed"
        ):
            return "submitted"
    except (ValueError, OSError, URLError):
        pass
    return "unconfirmed"
