import argparse
import json
import os
import uuid

from pathlib import Path
from datetime import datetime, timezone

import httpx

from agents.schemas import AgentReview

from config import (
    A2A_SERVER_URL,
    A2A_TIMEOUT
)


def request_technical_review(proposal, evidence):

    request_id = str(uuid.uuid4())

    timeout = httpx.Timeout(
        A2A_TIMEOUT,
        connect=10.0
    )

    with httpx.Client(timeout=timeout) as client:

        print("\n[A2A CLIENT] Discovering specialist")

        card_response = client.get(
            A2A_SERVER_URL
            + "/.well-known/agent-card.json"
        )

        card_response.raise_for_status()

        agent_card = card_response.json()

        print(
            "[A2A CLIENT] Agent:",
            agent_card["name"]
        )

        print(
            "[A2A CLIENT] Local process ID:",
            os.getpid()
        )

        print(
            "[A2A CLIENT] Request ID:",
            request_id
        )

        payload = {
            "proposal": proposal,
            "evidence": evidence
        }

        request_body = {

            "jsonrpc": "2.0",

            "id": request_id,

            "method": "message/send",

            "params": {

                "message": {

                    "kind": "message",

                    "role": "user",

                    "messageId": str(uuid.uuid4()),

                    "parts": [
                        {
                            "kind": "text",
                            "text": json.dumps(
                                payload,
                                ensure_ascii=False
                            )
                        }
                    ]
                },

                "configuration": {
                    "blocking": True
                }
            }
        }

        print(
            "[A2A CLIENT] Sending message/send"
        )

        response = client.post(
            agent_card["url"],
            json=request_body
        )

        response.raise_for_status()

        response_body = response.json()

    # Save the actual protocol exchange for debugging.
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    exchange = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),

        "client_process_id": os.getpid(),

        "agent_card": agent_card,

        "request": request_body,

        "response": response_body
    }

    log_file = (
        log_dir / f"a2a_exchange_{request_id}.json"
    )

    log_file.write_text(
        json.dumps(
            exchange,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    if response_body.get("id") != request_id:
        raise RuntimeError(
            "A2A response ID mismatch"
        )

    if "error" in response_body:
        raise RuntimeError(
            "A2A JSON-RPC request failed"
        )

    result = response_body["result"]

    if result.get("kind") != "message":
        raise RuntimeError(
            "Unexpected A2A response type"
        )

    if result.get("role") != "agent":
        raise RuntimeError(
            "Invalid A2A response role"
        )

    response_text = "\n".join(
        part["text"]
        for part in result["parts"]
        if part.get("kind") == "text"
    )

    specialist_response = json.loads(
        response_text
    )

    if not specialist_response.get("success"):
        raise RuntimeError(
            "Remote Technical Reviewer failed: "
            + specialist_response.get(
                "error", "Unknown error"
            )
        )

    review = AgentReview.model_validate(
        specialist_response["review"]
    )

    print("[A2A CLIENT] Response received")

    print(
        "[A2A CLIENT] Remote process ID:",
        specialist_response["process_id"]
    )

    print(
        "[A2A CLIENT] Verdict:",
        review.verdict
    )

    print(
        "[A2A CLIENT] Exchange saved:",
        log_file
    )

    return review


if __name__ == "__main__":

    from agents.evaluate import (
        load_proposal,
        collect_evidence
    )

    from agents.validation import (
        validate_citations
    )

    parser = argparse.ArgumentParser()

    parser.add_argument("proposal")

    args = parser.parse_args()

    proposal = load_proposal(args.proposal)

    _, groups = collect_evidence()

    review = request_technical_review(
        proposal,
        groups["technical"]
    )

    errors = validate_citations(
        review,
        groups["technical"]
    )

    print("\nTECHNICAL REVIEW:")

    print(
        json.dumps(
            review.model_dump(),
            indent=4,
            ensure_ascii=False
        )
    )

    print("\nCitation validation errors:", errors)