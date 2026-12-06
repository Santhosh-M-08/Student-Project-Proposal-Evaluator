from crewai import Agent

from agents.llm import get_llm


def create_evaluation_coordinator():
    return Agent(
        role="Evaluation Coordinator",

        goal=(
            "Combine the proposal, technical and "
            "budget reviews into a grounded draft "
            "evaluation. Identify disagreements "
            "and recommend policy-compliant solutions."
        ),

        backstory=(
            "You are an academic evaluation coordinator "
            "responsible for consolidating specialist "
            "reviews. You resolve disagreements using "
            "documented evidence, not majority voting. "
            "Mandatory policy constraints cannot be "
            "ignored. Unresolved conflicts and missing "
            "evidence must be referred to a human mentor. "
            "You cannot issue final human approval."
        ),

        llm=get_llm(),

        verbose=False,

        allow_delegation=False,

        max_iter=3,
        max_retry_limit=0
    )