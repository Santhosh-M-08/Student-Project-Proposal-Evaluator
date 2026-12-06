from crewai import Agent

from agents.llm import get_llm


def create_proposal_analyst():
    return Agent(
        role="Proposal Analyst",

        goal=(
            "Evaluate the completeness, objectives, "
            "scope and quality of student proposals "
            "using departmental guidelines and rubrics."
        ),

        backstory=(
            "You are an academic proposal evaluator "
            "experienced in reviewing student projects. "
            "You identify missing requirements, unclear "
            "objectives and unrealistic project plans. "
            "You never invent departmental policies."
        ),

        llm=get_llm(),

        verbose=False,

        allow_delegation=False,

        max_iter=3,
        max_retry_limit=0
    )