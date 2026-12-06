import os
import time
import logging

from config import OLLAMA_BASE_URL
from crewai import LLM


# Suppress approximate token counting warning
class TokenWarningFilter(logging.Filter):

    def filter(self, record):

        return not record.getMessage().startswith(
            "Using an approximate input token count"
        )


logging.getLogger(
    "crewai.llms.base_llm"
).addFilter(TokenWarningFilter())


def get_llm():

    model = os.getenv(
        "LLM_MODEL",
        "ollama/qwen3:4b-instruct"
    ).strip()

    temperature = float(
        os.getenv("LLM_TEMPERATURE", "0.1")
    )

    max_tokens = int(
        os.getenv("LLM_MAX_TOKENS", "2048")
    )

    timeout = int(
        os.getenv("LLM_TIMEOUT", "300")
    )

    # =====================================
    # OLLAMA - Local LLM
    # =====================================

    if model.startswith("ollama/"):

        return LLM(
            model=model,

            base_url=(
                OLLAMA_BASE_URL.rstrip("/") + "/v1"
            ),

            api_key="ollama",

            temperature=temperature,

            timeout=timeout,

            max_tokens=max_tokens,

            context_window_size=int(
                os.getenv("LLM_CONTEXT_WINDOW", "8192")
            )
        )

    # =====================================
    # GROQ - Cloud LLM
    # =====================================

    elif model.startswith("groq/"):

        api_key = os.getenv("GROQ_API_KEY")

        if not api_key:

            raise ValueError(
                "GROQ_API_KEY is missing from .env"
            )

        model_id = model.split("/", 1)[1]

        settings = {
            "model": f"openai/{model_id}",

            "custom_openai": True,

            "base_url": "https://api.groq.com/openai/v1",

            "api_key": api_key,

            "temperature": temperature,

            "timeout": timeout,

            "max_tokens": max_tokens,

            "context_window_size": 131072
        }

        if model_id.startswith("openai/gpt-oss"):

            settings["reasoning_effort"] = "low"

        elif model_id.startswith("qwen/"):

            settings["reasoning_effort"] = "none"

        return LLM(**settings)

    # =====================================
    # GEMINI - Cloud LLM
    # =====================================

    elif model.startswith("gemini/"):

        api_key = os.getenv("GOOGLE_API_KEY")

        if not api_key:

            raise ValueError(
                "GOOGLE_API_KEY is missing from .env"
            )

        return LLM(
            model=model,

            api_key=api_key,

            temperature=temperature,

            timeout=timeout,

            max_tokens=max_tokens
        )

    # =====================================
    # INVALID PROVIDER
    # =====================================

    else:

        raise ValueError(
            f"Unsupported LLM provider: {model}"
        )


# =========================================
# CONNECTION TEST
# =========================================

if __name__ == "__main__":

    print("Testing LLM connection...")

    print(
        "Configured model:",
        os.getenv("LLM_MODEL")
    )

    llm = get_llm()

    print("Model:", llm.model)

    print(
        "Usable context window:",
        llm.get_context_window_size()
    )

    start = time.perf_counter()

    response = llm.call(
        "Reply with only: LLM connection successful"
    )

    elapsed = time.perf_counter() - start

    print("Response:", response)

    print(
        f"Response time: {elapsed:.2f} seconds"
    )