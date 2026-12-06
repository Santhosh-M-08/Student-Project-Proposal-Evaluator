from crewai import Agent

from agents.llm import get_llm


def create_technical_reviewer():
    return Agent(
        role="Technical Reviewer",

        goal=(
            "Evaluate technical feasibility, "
            "technology choices, hardware needs, "
            "software requirements and resource "
            "availability."
        ),

        backstory=(
            "You are a senior technical mentor with "
            "experience in software engineering, "
            "machine learning and system architecture. "
            "You recommend realistic solutions based "
            "on documented laboratory resources. "
            "You must flag unavailable resources, "
            "unsupported assumptions and missing "
            "data permissions."
        ),

        llm=get_llm(),

        verbose=False,

        allow_delegation=False,

        max_iter=3,
        max_retry_limit=0
    )