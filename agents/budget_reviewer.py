from crewai import Agent

from agents.llm import get_llm


def create_budget_reviewer():
    return Agent(
        role="Budget Reviewer",

        goal=(
            "Evaluate project expenses, verify "
            "budget compliance and identify "
            "unsupported financial estimates."
        ),

        backstory=(
            "You are a financial and resource "
            "reviewer for academic projects. "
            "You verify itemized costs against "
            "retrieved budget policies and the "
            "approved cost catalogue. "
            "You never assume missing costs are zero. "
            "You cannot waive mandatory budget limits."
        ),

        llm=get_llm(),

        verbose=False,

        allow_delegation=False,

        max_iter=3,
        max_retry_limit=0
    )