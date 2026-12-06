import asyncio
import json
import os
import logging

import uvicorn

from crewai import Crew, Process

from a2a.server.agent_execution import (
    AgentExecutor,
    RequestContext
)

from a2a.server.events import EventQueue

from a2a.server.apps import (
    A2AStarletteApplication
)

from a2a.server.request_handlers import (
    DefaultRequestHandler
)

from a2a.server.tasks import InMemoryTaskStore

from a2a.types import (
    AgentCard,
    AgentCapabilities,
    AgentSkill,
    UnsupportedOperationError
)

from a2a.utils import new_agent_text_message
from a2a.utils.errors import ServerError

from agents.schemas import AgentReview

from agents.technical_reviewer import (
    create_technical_reviewer
)

from agents.evaluate import (
    create_task,
    format_evidence
)

from config import (
    A2A_SERVER_HOST,
    A2A_SERVER_PORT,
    A2A_SERVER_URL
)


logger = logging.getLogger(__name__)


def run_technical_review(proposal, evidence):

    agent = create_technical_reviewer()

    task = create_task(
        agent,
        (
            "Independently evaluate technical feasibility, "
            "hardware requirements, software choices, "
            "laboratory resources and data permissions. "
            "Identify mandatory technical constraints. "
            "Do not evaluate unrelated financial matters. "
            "Use only the supplied evidence."
        ),
        "technical_evidence"
    )

    crew = Crew(
        agents=[agent],
        tasks=[task],
        process=Process.sequential,
        verbose=False,
        memory=False
    )

    crew.kickoff(
        inputs={
            "proposal": proposal,
            "technical_evidence": format_evidence(
                evidence
            )
        }
    )

    if task.output is None:
        raise RuntimeError(
            "Technical reviewer produced no output"
        )

    review = task.output.pydantic

    if review is None:
        review = AgentReview.model_validate_json(
            task.output.raw
        )

    return review.model_dump()


class TechnicalReviewerExecutor(AgentExecutor):

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue
    ):

        print("\n[A2A SERVER] Request received")
        print("[A2A SERVER] Process ID:", os.getpid())

        try:

            payload = json.loads(
                context.get_user_input()
            )

            proposal = payload["proposal"]
            evidence = payload["evidence"]

            if not isinstance(proposal, str):
                raise ValueError("Invalid proposal")

            if not isinstance(evidence, list):
                raise ValueError("Invalid evidence")

            print(
                "[A2A SERVER] Evidence passages:",
                len(evidence)
            )

            review = await asyncio.to_thread(
                run_technical_review,
                proposal,
                evidence
            )

            response = {
                "success": True,
                "agent": "Technical Reviewer",
                "process_id": os.getpid(),
                "review": review
            }

        except Exception as error:

            logger.exception(
                "Technical review failed"
            )

            response = {
                "success": False,
                "agent": "Technical Reviewer",
                "process_id": os.getpid(),
                "error": type(error).__name__
            }

        await event_queue.enqueue_event(
            new_agent_text_message(
                json.dumps(
                    response,
                    ensure_ascii=False
                ),
                context_id=context.context_id
            )
        )

        print("[A2A SERVER] Response sent")


    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue
    ):

        raise ServerError(
            error=UnsupportedOperationError()
        )


skill = AgentSkill(
    id="technical_proposal_review",

    name="Technical Proposal Review",

    description=(
        "Evaluates student project technical "
        "feasibility using retrieved departmental "
        "policies and laboratory resource documents."
    ),

    tags=[
        "education",
        "technical-review",
        "rag",
        "crewai"
    ],

    examples=[
        "Evaluate a student software project proposal",
        "Check hardware and resource requirements"
    ]
)


agent_card = AgentCard(

    name="Technical Reviewer",

    description=(
        "Independent technical specialist for "
        "student project evaluation"
    ),

    url=A2A_SERVER_URL + "/",

    version="1.0.0",

    protocol_version="0.3.0",

    capabilities=AgentCapabilities(
        streaming=False
    ),

    default_input_modes=["text/plain"],

    default_output_modes=["text/plain"],

    skills=[skill]
)


request_handler = DefaultRequestHandler(

    agent_executor=TechnicalReviewerExecutor(),

    task_store=InMemoryTaskStore()
)


server = A2AStarletteApplication(

    agent_card=agent_card,

    http_handler=request_handler
)


app = server.build()


if __name__ == "__main__":

    print("=" * 60)
    print("TECHNICAL REVIEWER A2A SERVER")
    print("=" * 60)

    print("Process ID:", os.getpid())
    print("Server URL:", A2A_SERVER_URL)

    uvicorn.run(
        app,
        host=A2A_SERVER_HOST,
        port=A2A_SERVER_PORT
    )